from datetime import date

from django.urls import reverse

from ..models import Credit, Franchise, Genre, LibraryEntry, Person, Tag, Work
from .base import BaseTests


class WorkSearchTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.url = reverse("work-list")
        self.film = Work.objects.create(title="Project Hail Mary", media_type="movie")
        directors = [Person.objects.create(first_name="Phil", last_name="Lord"),
                     Person.objects.create(first_name="Christopher", last_name="Miller")]
        for person in directors:
            Credit.objects.create(work=self.film, person=person, role="director")
        # The same person with a second role must not duplicate the result.
        Credit.objects.create(work=self.film, person=directors[0], role="author")

    def found(self, search):
        return sorted(item["title"] for item in self.client.get(self.url, {"search": search}).data["results"])

    def test_finds_works_by_creator_name(self):
        self.assertEqual(self.found("Lord"), ["Project Hail Mary"])
        self.assertEqual(self.found("christopher"), ["Project Hail Mary"])

    def test_words_can_match_the_name_in_any_order(self):
        self.assertEqual(self.found("Phil Lord"), ["Project Hail Mary"])
        self.assertEqual(self.found("Lord Phil"), ["Project Hail Mary"])
        self.assertEqual(self.found("hail lord"), ["Project Hail Mary"])  # title word + creator word

    def test_every_word_must_match(self):
        self.assertEqual(self.found("Phil Herbert"), [])

    def test_title_search_still_works(self):
        self.assertEqual(self.found("dune"), ["Dune"])

    def test_accents_are_ignored_on_both_sides(self):
        album = Work.objects.create(title="Shout at the Devil", media_type="music")
        band = Person.objects.create(last_name="Mötley Crüe")
        Credit.objects.create(work=album, person=band, role="artist")
        Work.objects.create(title="Ziemia obiecana. Łódź", media_type="movie")
        Work.objects.create(title="Motorhead", media_type="music")
        # Short text is matched literally, so this is not the typo tolerance at work.
        self.assertEqual(self.found("Mot"), ["Motorhead", "Shout at the Devil"])
        self.assertEqual(self.found("crue"), ["Shout at the Devil"])
        self.assertEqual(self.found("lodz"), ["Ziemia obiecana. Łódź"])
        self.assertEqual(self.found("ŁÓDŹ"), ["Ziemia obiecana. Łódź"])
        self.assertEqual(self.found("dùne"), ["Dune"])  # an accent typed by the user
        creator = self.client.get(self.url, {"creator": "motley"}).data["results"]
        self.assertEqual([item["title"] for item in creator], ["Shout at the Devil"])

    def test_franchise_search_ignores_accents(self):
        Franchise.objects.create(name="Wiedźmin")
        found = self.client.get(reverse("franchise-list"), {"search": "wiedzmin"}).data["results"]
        self.assertEqual([item["name"] for item in found], ["Wiedźmin"])


class BrowseTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.url = reverse("work-list")
        self.fantasy = Genre.objects.create(name="Fantasy")
        self.scifi = Genre.objects.create(name="Sci-fi")
        self.catalogue.release_date = date(1965, 8, 1)
        self.catalogue.save()
        self.catalogue.genres.add(self.scifi)
        self.hobbit = Work.objects.create(title="Hobbit", media_type="book", release_date=date(1937, 9, 21))
        self.hobbit.genres.add(self.fantasy)
        self.witcher = Work.objects.create(
            title="Wiedźmin 3: Dziki Gon", original_title="The Witcher 3: Wild Hunt",
            media_type="game", release_date=date(2015, 5, 19),
        )
        self.witcher.genres.add(self.fantasy)
        self.album = Work.objects.create(title="Kind of Blue", media_type="music")
        tolkien = Person.objects.create(first_name="John Ronald Reuel", last_name="Tolkien")
        Credit.objects.create(work=self.hobbit, person=tolkien, role="author")
        # Two roles of the same person must not repeat the work.
        Credit.objects.create(work=self.hobbit, person=tolkien, role="artist")
        herbert = Person.objects.create(first_name="Frank", last_name="Herbert")
        Credit.objects.create(work=self.catalogue, person=herbert, role="author")

    def get(self, **params):
        return self.client.get(self.url, params)

    def found(self, **params):
        response = self.get(**params)
        self.assertEqual(response.status_code, 200, response.data)
        return self.titles(response)

    def test_several_media_types(self):
        self.assertEqual(self.found(media_type="game,music"), ["Kind of Blue", "Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.get(media_type="book,film").status_code, 400)

    def test_any_of_several_genres(self):
        response = self.client.get(f"{self.url}?genre={self.fantasy.id}&genre={self.scifi.id}")
        self.assertEqual(self.titles(response), ["Dune", "Hobbit", "Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.found(genre=self.scifi.id), ["Dune"])

    def test_release_years(self):
        self.assertEqual(self.found(year_from=1960), ["Dune", "Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.found(year_to=1965), ["Dune", "Hobbit"])
        self.assertEqual(self.found(year_from=1960, year_to=1970), ["Dune"])
        self.assertEqual(self.get(year_from="dawno").status_code, 400)

    def test_creator(self):
        self.assertEqual(self.found(creator="tolkien"), ["Hobbit"])
        self.assertEqual(self.found(creator="Frank Herbert"), ["Dune"])
        # Both words must belong to the same person.
        self.assertEqual(self.found(creator="Frank Tolkien"), [])

    def test_filters_combine(self):
        self.assertEqual(self.found(genre=self.fantasy.id, media_type="book"), ["Hobbit"])
        self.assertEqual(self.found(genre=self.fantasy.id, year_from=2000, media_type="book"), [])

    def test_own_tag(self):
        self.login()
        tag = Tag.objects.create(owner=self.alice, name="do kupienia")
        entry = LibraryEntry.objects.create(user=self.alice, work=self.hobbit)
        entry.tags.add(tag)
        self.assertEqual(self.found(tag=tag.id), ["Hobbit"])
        # Someone else's tag finds nothing, and guests cannot filter by tags.
        self.login(self.bob)
        self.assertEqual(self.found(tag=tag.id), [])
        self.client.force_authenticate(None)
        self.assertEqual(self.found(tag=tag.id), [])
        self.assertEqual(self.get(tag="x").status_code, 400)

    def test_orderings(self):
        self.assertEqual(self.found(), ["Dune", "Hobbit", "Kind of Blue", "Wiedźmin 3: Dziki Gon"])
        # Newest release first, works without a date last.
        self.assertEqual(
            self.found(ordering="new"), ["Wiedźmin 3: Dziki Gon", "Dune", "Hobbit", "Kind of Blue"]
        )
        # The latest added work first.
        added = Work.objects.filter(title__in=self.found()).order_by("-id").values_list("title", flat=True)
        self.assertEqual(self.found(ordering="added"), list(added))
        for user in (self.alice, self.bob):
            LibraryEntry.objects.create(user=user, work=self.album)
        LibraryEntry.objects.create(user=self.alice, work=self.hobbit)
        self.assertEqual(self.found(ordering="popular")[:2], ["Kind of Blue", "Hobbit"])
        self.assertEqual(self.get(ordering="random").status_code, 400)

    def test_popular_is_not_inflated_by_filter_joins(self):
        LibraryEntry.objects.create(user=self.alice, work=self.catalogue)
        LibraryEntry.objects.create(user=self.bob, work=self.catalogue)
        LibraryEntry.objects.create(user=self.alice, work=self.hobbit)
        # Hobbit has two credits of Tolkien; the join must not double its count.
        response = self.found(ordering="popular", search="e")
        self.assertEqual(response[0], "Dune")

    def test_search_tolerates_typos_from_three_letters(self):
        self.assertEqual(self.found(search="Hobbti"), ["Hobbit"])
        self.assertEqual(self.found(search="wiedzmin"), ["Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.found(search="witcer"), ["Wiedźmin 3: Dziki Gon"])  # original title
        self.assertEqual(self.found(search="xyzzy"), [])

    def test_short_search_is_literal(self):
        self.assertEqual(self.found(search="hb"), [])
        self.assertEqual(self.found(search="ob"), ["Hobbit"])

    def test_best_match_first_when_searching(self):
        Work.objects.create(title="Hobbit: An Unexpected Journey", media_type="movie")
        Work.objects.create(title="A Hobbit Cookbook", media_type="book")
        self.assertEqual(self.found(search="hobbit")[0], "Hobbit")
        # An explicit ordering wins over the match.
        self.assertEqual(self.found(search="hobbit", ordering="title")[0], "A Hobbit Cookbook")

    def test_browse_does_not_show_user_works(self):
        Work.objects.create(title="Hobbit fanfic", media_type="book", created_by=self.alice)
        self.login()
        self.assertNotIn("Hobbit fanfic", self.found(search="hobbit"))
