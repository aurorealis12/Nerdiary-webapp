from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from library.models import (
    Collection,
    CollectionEntry,
    Credit,
    Franchise,
    Genre,
    MusicDetails,
    Person,
    Work,
)


def person(full_name):
    *first, last = full_name.split()
    return Person.objects.get_or_create(first_name=" ".join(first), last_name=last)[0]


class Command(BaseCommand):
    help = "Adds a few catalogue works, genres and a franchise to try the app locally (DEBUG only)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo is for development only (DEBUG=True).")

        genres = {name: Genre.objects.get_or_create(name=name)[0] for name in ("Fantasy", "Science fiction", "Jazz", "RPG")}

        def work(title, media_type, year, creator, role, genre, **extra):
            item, created = Work.objects.get_or_create(
                title=title, media_type=media_type, created_by=None,
                defaults={"release_date": date(year, 1, 1), **extra},
            )
            if created:
                item.genres.add(genres[genre])
                Credit.objects.create(work=item, person=person(creator), role=role)
            return item

        witcher = Franchise.objects.get_or_create(name="Wiedźmin")[0]
        books = Collection.objects.get_or_create(name="Saga o Wiedźminie", kind="książki")[0]
        games = Collection.objects.get_or_create(name="Gry", kind="gry")[0]
        books.franchises.add(witcher)
        games.franchises.add(witcher)
        for position, title, year in (
            ("1", "Miecz przeznaczenia", 1992),
            ("2", "Ostatnie życzenie", 1993),
            ("3", "Krew elfów", 1994),
        ):
            book = work(title, "book", year, "Andrzej Sapkowski", "author", "Fantasy")
            CollectionEntry.objects.get_or_create(collection=books, work=book, defaults={"position": position})
        game = work("Wiedźmin 3: Dziki Gon", "game", 2015, "CD Projekt RED", "developer", "RPG")
        CollectionEntry.objects.get_or_create(collection=games, work=game, defaults={"position": "3"})

        dune = Collection.objects.get_or_create(name="Kroniki Diuny", kind="książki")[0]
        for position, title, year in (("1", "Diuna", 1965), ("2", "Mesjasz Diuny", 1969)):
            book = work(title, "book", year, "Frank Herbert", "author", "Science fiction")
            CollectionEntry.objects.get_or_create(collection=dune, work=book, defaults={"position": position})

        album = work("Kind of Blue", "music", 1959, "Miles Davis", "artist", "Jazz")
        MusicDetails.objects.get_or_create(work=album, defaults={"kind": "album", "label": "Columbia"})

        self.stdout.write(self.style.SUCCESS(f"Catalogue works: {Work.objects.filter(created_by=None).count()}"))
