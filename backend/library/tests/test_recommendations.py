import math

from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APITestCase

from .. import recommendations as rec
from ..models import Collection, CollectionEntry, Credit, Genre, LibraryEntry, Person, UserList, Work

User = get_user_model()


class MeasureTests(APITestCase):
    def test_taste(self):
        self.assertEqual([rec.taste("completed", r) for r in (5, 4, 3, 2, 1)], [1, 0.5, 0, -0.5, -1])
        self.assertGreater(rec.taste("completed", None), 0)
        self.assertLess(rec.taste("dropped", None), 0)

    def test_inverse_distance(self):
        self.assertEqual(rec.inverse_distance(0, 2), 1)
        self.assertEqual(rec.inverse_distance(2, 2), 0)
        self.assertGreater(rec.inverse_distance(0.5, 2), rec.inverse_distance(1, 2))

    def test_work_similarity(self):
        a = {"person:1": 3.0, "genre:1": 1.0, "type:book": 0.5}
        self.assertAlmostEqual(rec.work_similarity(a, dict(a)), 1)
        same_author = {"person:1": 3.0, "genre:2": 1.0, "type:book": 0.5}
        same_genre = {"person:2": 3.0, "genre:1": 1.0, "type:book": 0.5}
        self.assertGreater(rec.work_similarity(a, same_author), rec.work_similarity(a, same_genre))
        # The media type alone is no likeness.
        self.assertEqual(rec.work_similarity(a, {"person:9": 3.0, "type:book": 0.5}), 0)
        self.assertLessEqual(rec.work_distance(a, {"genre:5": 1.0}), math.sqrt(2) + 1e-9)

    def test_people_similarity(self):
        mine = {1: 1.0, 2: -1.0, 3: 0.5}
        self.assertEqual(rec.people_similarity(mine, {1: 1.0})[0], 0)  # one work in common is not enough
        alike = rec.people_similarity(mine, {1: 1.0, 2: -1.0, 3: 0.5})[0]
        opposite = rec.people_similarity(mine, {1: -1.0, 2: 1.0, 3: -0.5})[0]
        self.assertGreater(alike, 0.5)
        self.assertLess(opposite, alike)


class SuggestionBase(APITestCase):
    def setUp(self):
        self.ala = User.objects.create_user("ala", "ala@example.com", "x")
        self.olek = User.objects.create_user("olek", "olek@example.com", "x")
        self.ewa = User.objects.create_user("ewa", "ewa@example.com", "x")
        self.fantasy = Genre.objects.create(name="Fantasy")
        self.crime = Genre.objects.create(name="Kryminał")
        self.sapkowski = Person.objects.create(first_name="Andrzej", last_name="Sapkowski")
        self.mroz = Person.objects.create(first_name="Remigiusz", last_name="Mróz")

    def book(self, title, author=None, genre=None, **kwargs):
        work = Work.objects.create(title=title, media_type=kwargs.pop("media_type", "book"), **kwargs)
        if author:
            Credit.objects.create(work=work, person=author, role="author")
        if genre:
            work.genres.add(genre)
        return work

    def read(self, user, work, rating=None, status="completed"):
        return LibraryEntry.objects.create(user=user, work=work, status=status, rating=rating)

    def suggested(self, user=None, **params):
        self.client.force_authenticate(user or self.ala)
        response = self.client.get(reverse("work-suggested"), params)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def titles(self, data, reason=None):
        return [item["work"]["title"] for item in data if reason is None or item["reason"] == reason]


class SuggestionTests(SuggestionBase):
    def test_login_required(self):
        self.assertIn(self.client.get(reverse("work-suggested")).status_code, (401, 403))

    def test_liked_author_suggests_their_other_books(self):
        liked = self.book("Ostatnie życzenie", self.sapkowski, self.fantasy)
        self.book("Krew elfów", self.sapkowski, self.fantasy)
        self.book("Kasacja", self.mroz, self.crime)
        self.read(self.ala, liked, 5)
        data = self.suggested()
        self.assertEqual(data[0]["work"]["title"], "Krew elfów")
        self.assertEqual(data[0]["reason"], "similar")
        self.assertEqual(data[0]["because"], {"id": liked.id, "title": "Ostatnie życzenie"})
        self.assertNotIn("Ostatnie życzenie", self.titles(data))  # already in the library

    def test_low_rating_keeps_similar_works_away(self):
        disliked = self.book("Kasacja", self.mroz, self.crime)
        self.book("Zaginięcie", self.mroz, self.crime)
        self.read(self.ala, disliked, 1)
        # Even people who loved it do not get it suggested.
        other = self.book("Inna", self.sapkowski)
        for user in (self.olek, self.ewa):
            self.read(user, disliked, 1)
            self.read(user, other, 4)
            self.read(user, Work.objects.get(title="Zaginięcie"), 5)
        self.read(self.ala, other, 4)
        self.assertNotIn("Zaginięcie", self.titles(self.suggested()))

    def test_middle_rating_is_neutral(self):
        meh = self.book("Ostatnie życzenie", self.sapkowski, self.fantasy)
        self.book("Krew elfów", self.sapkowski, self.fantasy)
        self.read(self.ala, meh, 3)
        self.assertEqual(self.titles(self.suggested(), "similar"), [])

    def test_people_with_a_similar_taste(self):
        a, b = self.book("A"), self.book("B")
        hit = self.book("Hit ludzi o podobnym guście")
        flop = self.book("Hit ludzi o innym guście")
        self.read(self.ala, a, 5)
        self.read(self.ala, b, 1)
        self.read(self.olek, a, 5)
        self.read(self.olek, b, 2)
        self.read(self.olek, hit, 5)
        self.read(self.ewa, a, 1)
        self.read(self.ewa, b, 5)
        self.read(self.ewa, flop, 5)
        data = self.suggested()
        self.assertEqual(self.titles(data, "people"), ["Hit ludzi o podobnym guście"])
        self.assertEqual(data[0]["people"], 1)
        self.assertNotIn("Hit ludzi o innym guście", self.titles(data, "people"))

    def test_hidden_lists_and_private_works_are_not_used(self):
        a, b = self.book("A"), self.book("B")
        secret = self.book("Sekret")
        private = self.book("Prywatne Olka", created_by=self.olek)
        for work, rating in ((a, 5), (b, 1)):
            self.read(self.ala, work, rating)
            self.read(self.olek, work, rating)
        hidden = UserList.objects.create(owner=self.olek, name="Ukryta", is_public=False)
        self.read(self.olek, secret, 5).lists.add(hidden)
        self.read(self.olek, private, 5)
        data = self.suggested()
        # Sekret may only fill up the list as a new catalogue work, with nothing about who has it.
        self.assertEqual([item["reason"] for item in data if item["work"]["title"] == "Sekret"], ["new"])
        self.assertNotIn("Prywatne Olka", self.titles(data))

    def test_series_counts_as_likeness(self):
        series = Collection.objects.create(name="Diuna")
        first, second = self.book("Diuna"), self.book("Mesjasz Diuny")
        CollectionEntry.objects.create(collection=series, work=first, position="1")
        CollectionEntry.objects.create(collection=series, work=second, position="2")
        self.read(self.ala, first, 4)
        self.assertEqual(self.titles(self.suggested(), "similar"), ["Mesjasz Diuny"])

    def test_popular_fill_up_and_type_filter(self):
        self.book("Film", media_type="movie")
        popular = self.book("Czytane przez wielu")
        self.read(self.olek, popular, 5)
        self.read(self.ewa, popular, 4)
        data = self.suggested()
        self.assertEqual(data[0]["work"]["title"], "Czytane przez wielu")
        self.assertEqual(data[0]["reason"], "popular")
        self.assertEqual(data[1]["reason"], "new")
        self.assertEqual(self.titles(self.suggested(type="movie")), ["Film"])
        self.client.force_authenticate(self.ala)
        self.assertEqual(self.client.get(reverse("work-suggested"), {"type": "x"}).status_code, 400)

    def test_number_of_queries_does_not_grow(self):
        def count():
            self.client.force_authenticate(self.ala)
            with CaptureQueriesContext(connection) as queries:
                self.client.get(reverse("work-suggested"))
            return len(queries)

        liked = self.book("Ostatnie życzenie", self.sapkowski, self.fantasy)
        self.read(self.ala, liked, 5)
        self.read(self.olek, liked, 5)
        self.read(self.ala, self.book("Inna", self.mroz), 2)
        self.read(self.olek, Work.objects.get(title="Inna"), 2)
        self.book("Krew elfów", self.sapkowski, self.fantasy)
        small = count()
        for i in range(8):
            work = self.book(f"Książka {i}", self.sapkowski, self.fantasy)
            self.read(self.olek if i % 2 else self.ewa, work, 4)
            self.read(self.ala, self.book(f"Przeczytana {i}", self.sapkowski), 4)
        self.assertEqual(count(), small)


class WorkPageSuggestionTests(SuggestionBase):
    def test_like_this_work_and_liked_by_its_fans(self):
        page = self.book("Ostatnie życzenie", self.sapkowski, self.fantasy)
        self.book("Krew elfów", self.sapkowski, self.fantasy)
        fans_pick = self.book("Ulubione fanów")
        self.read(self.olek, page, 5)
        self.read(self.olek, fans_pick, 5)
        data = self.suggested(work=page.id)
        self.assertEqual(data[0]["work"]["title"], "Krew elfów")
        self.assertEqual((data[0]["reason"], data[0]["because"]["id"]), ("similar", page.id))
        fans = [item for item in data if item["work"]["title"] == "Ulubione fanów"]
        self.assertEqual((fans[0]["reason"], fans[0]["people"]), ("also_liked", 1))
        self.assertNotIn("Ostatnie życzenie", self.titles(data))

    def test_own_low_ratings_still_count(self):
        page = self.book("Ostatnie życzenie", self.sapkowski, self.fantasy)
        disliked = self.book("Kasacja", self.mroz, self.crime)
        self.book("Zaginięcie", self.mroz, self.fantasy)  # a fantasy genre, but by an author Ala dislikes
        self.read(self.ala, disliked, 1)
        self.assertNotIn("Zaginięcie", self.titles(self.suggested(work=page.id)))

    def test_private_work_of_somebody_else(self):
        private = self.book("Prywatne Olka", created_by=self.olek)
        self.client.force_authenticate(self.ala)
        self.assertEqual(self.client.get(reverse("work-suggested"), {"work": private.id}).status_code, 404)
        self.assertEqual(self.client.get(reverse("work-suggested"), {"work": "x"}).status_code, 400)

    def test_fans_favourites_of_the_same_type_first(self):
        page = self.book("Diuna")
        same, other = self.book("Inna książka"), self.book("Gra", media_type="game")
        self.read(self.olek, page, 5)
        self.read(self.olek, other, 5)
        self.read(self.olek, same, 5)
        self.assertEqual(self.titles(self.suggested(work=page.id)), ["Inna książka", "Gra"])
