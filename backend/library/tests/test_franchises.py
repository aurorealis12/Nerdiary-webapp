from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from ..models import Collection, CollectionEntry, Credit, Franchise, Person, Work
from .base import BaseTests


class FranchiseApiTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.witcher = Franchise.objects.create(name="Wiedźmin")
        self.books = Collection.objects.create(name="Saga o Wiedźminie", kind="books")
        self.games = Collection.objects.create(name="Gry", kind="games")
        self.books.franchises.add(self.witcher)
        self.games.franchises.add(self.witcher)
        self.volumes = {}
        for position in ("1", "2", "10", "Prequel"):
            work = Work.objects.create(title=f"Book {position}", media_type="book")
            CollectionEntry.objects.create(collection=self.books, work=work, position=position)
            self.volumes[position] = work
        self.game = Work.objects.create(title="Wild Hunt", media_type="game")
        CollectionEntry.objects.create(collection=self.games, work=self.game, position="3")

    def universe(self, work):
        return self.client.get(reverse("work-universe", args=[work.id]))

    def test_universe_has_the_whole_franchise_with_works_in_natural_order(self):
        response = self.universe(self.volumes["2"])
        self.assertEqual(response.status_code, 200)
        franchise = response.data["franchises"][0]
        self.assertEqual(franchise["name"], "Wiedźmin")
        collections = {item["name"]: item for item in franchise["collections"]}
        self.assertEqual(set(collections), {"Saga o Wiedźminie", "Gry"})
        titles = [entry["work"]["title"] for entry in collections["Saga o Wiedźminie"]["entries"]]
        self.assertEqual(titles, ["Book 1", "Book 2", "Book 10", "Book Prequel"])
        self.assertEqual(collections["Gry"]["entries"][0]["work"]["title"], "Wild Hunt")
        self.assertEqual(response.data["collections"], [])

    def test_the_same_tree_is_shown_from_another_work_of_the_franchise(self):
        names = [item["name"] for item in self.universe(self.game).data["franchises"]]
        self.assertEqual(names, ["Wiedźmin"])

    def test_series_without_a_franchise_is_listed_separately(self):
        dune = Collection.objects.create(name="Dune", kind="books")
        CollectionEntry.objects.create(collection=dune, work=self.catalogue, position="1")
        data = self.universe(self.catalogue).data
        self.assertEqual(data["franchises"], [])
        self.assertEqual([item["name"] for item in data["collections"]], ["Dune"])

    def test_work_in_no_series_has_an_empty_universe(self):
        self.assertEqual(self.universe(self.catalogue).data, {"franchises": [], "collections": []})

    def test_guests_can_read_the_universe(self):
        self.assertEqual(self.universe(self.game).status_code, 200)

    def test_users_own_works_are_not_in_the_tree(self):
        CollectionEntry.objects.create(collection=self.books, work=self.bobs_work, position="4")
        self.login(self.bob)
        entries = self.universe(self.game).data["franchises"][0]["collections"][0]["entries"]
        self.assertNotIn("Bob notes", [entry["work"]["title"] for entry in entries])
        self.assertEqual(self.universe(self.bobs_work).data, {"franchises": [], "collections": []})

    def test_franchise_list_searches_by_name(self):
        Franchise.objects.create(name="Star Wars")
        found = self.client.get(reverse("franchise-list"), {"search": "wied"})
        self.assertEqual([item["name"] for item in found.data["results"]], ["Wiedźmin"])
        self.assertEqual(set(found.data["results"][0]), {"id", "name"})

    def test_franchise_detail_has_the_tree(self):
        response = self.client.get(reverse("franchise-detail", args=[self.witcher.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["collections"]), 2)

    def test_franchises_cannot_be_changed_through_the_api(self):
        self.login()
        response = self.client.delete(reverse("franchise-detail", args=[self.witcher.id]))
        self.assertEqual(response.status_code, 405)

    def test_number_of_queries_does_not_grow_with_the_number_of_works(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.universe(self.game).status_code, 200)
            return len(queries)

        def add_work(number):
            work = Work.objects.create(title=f"Extra {number}", media_type="book")
            person = Person.objects.create(first_name="Ann", last_name=str(number))
            Credit.objects.create(work=work, person=person, role="author")
            CollectionEntry.objects.create(collection=self.books, work=work, position=str(20 + number))

        # With one creator there already, so that the query for the people is counted too.
        add_work(0)
        before = count()
        for number in range(1, 6):
            add_work(number)
        self.assertEqual(count(), before)
