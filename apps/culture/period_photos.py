"""Licensed street photographs that show a country in the years being visited.

Presentation only: a photograph never supports a price. The caption always names the real place and
year, and a trip outside a photograph's years keeps today's landmark instead. Files live in
``static/images/period-photos``; creators and licences are listed in its README.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from django.templatetags.static import static
from django.utils.translation import gettext as _

from apps.common.data_text import local_text

PERIOD_PHOTO_WIDTHS = (640, 1200)


@dataclass(frozen=True, slots=True)
class PeriodPhoto:
    country_code: str
    slug: str
    place: str
    dated: str
    # The trip years this street may stand for.
    first_year: int
    last_year: int
    creator: str
    licence: str
    file_name: str
    width: int
    height: int

    def static_path(self, width: int) -> str:
        return f"images/period-photos/{self.country_code.lower()}-{self.slug}-{width}.webp"

    @property
    def source_url(self) -> str:
        return "https://commons.wikimedia.org/wiki/File:" + quote(self.file_name.replace(" ", "_"))


PERIOD_PHOTOS: tuple[PeriodPhoto, ...] = (
    PeriodPhoto(
        "FI",
        "aleksanterinkatu-1968",
        "Aleksanterinkatu, Helsinki",
        "November 1968",
        1963,
        1974,
        "Simo Rista, Helsinki City Museum",
        "CC BY 4.0",
        "Helsinki 1968, Aleksanterinkatu 21 - ser014832 - hkm.HKMS000005-km0000nk67.jpg",
        1200,
        764,
    ),
    PeriodPhoto(
        "JP",
        "ginza-1971",
        "Ginza, Tokyo",
        "1971",
        1965,
        1979,
        "Wilford Peloquin",
        "CC BY 2.0",
        "831a Ginza, Tokyo, Japan 1971 (51420453077).jpg",
        1200,
        1200,
    ),
    PeriodPhoto(
        "FR",
        "paris-traffic-1965",
        "Traffic police, Paris",
        "1965",
        1960,
        1973,
        "Willem van de Poll, Nationaal Archief",
        "CC0",
        "Agent regelt het verkeer, Bestanddeelnr 254-0638.jpg",
        1200,
        1000,
    ),
    PeriodPhoto(
        "GB",
        "piccadilly-circus-1960",
        "Piccadilly Circus, London",
        "September 1960",
        1960,
        1970,
        "Ben Brooksbank",
        "CC BY-SA 2.0",
        "Piccadilly Circus, 1960 - geograph.org.uk - 4660469.jpg",
        1200,
        667,
    ),
    PeriodPhoto(
        "US",
        "47th-street-1973",
        "47th Street, Chicago",
        "June 1973",
        1965,
        1980,
        "John H. White, US National Archives",
        "public domain",
        "SCENE IN SOUTH SIDE CHICAGO ON 47TH STREET, A BUSY THOROUGHFARE WHERE MANY SMALL BLACK "
        "BUSINESSES ARE LOCATED MANY OF... - NARA - 556224.jpg",
        1200,
        800,
    ),
    PeriodPhoto(
        "SG",
        "raffles-square-1963",
        "Raffles Square, Singapore",
        "about 1963",
        1960,
        1971,
        "David Pirmann",
        "CC BY 2.0",
        "SG Singapore Raffles Square - 1963 (W63-K27-15).jpg",
        1200,
        800,
    ),
    PeriodPhoto(
        "CH",
        "bahnhofstrasse-1979",
        "Christmas lights on Bahnhofstrasse, Zürich",
        "December 1979",
        1973,
        1986,
        "Patrick Lüthy, ETH-Bibliothek Zürich",
        "CC BY-SA 4.0",
        "Zürich Bahnhofstrasse Weihnachtsbeleuchtung 1979.jpg",
        1200,
        955,
    ),
    PeriodPhoto(
        "DK",
        "stroget-1970",
        "Strøget, Copenhagen",
        "1970",
        1965,
        1976,
        "Fortepan / Pál Schiffer",
        "CC BY-SA 3.0",
        "Klosterstraede és a Stroget kereszteződése. Fortepan 30504.jpg",
        1200,
        994,
    ),
    PeriodPhoto(
        "SE",
        "sergelgatan-1966",
        "Sergelgatan, Stockholm",
        "1966",
        1961,
        1974,
        "Fortepan / Gyöngyi",
        "CC BY-SA 3.0",
        "Sergelgatan a Sergels torg felől. Fortepan 23499.jpg",
        1200,
        994,
    ),
    PeriodPhoto(
        "PL",
        "pko-rotunda-1981",
        "PKO savings bank, Warsaw",
        "1981",
        1976,
        1989,
        "Fortepan / Attila Jankó",
        "CC BY-SA 3.0",
        "Varsó. A PKO Bank Rotunda nevezetű épülete az ulica Marszalkowska és az Aleje Jerozolimskie kereszteződésénél. Fortepan 20798.jpg",
        1200,
        769,
    ),
    PeriodPhoto(
        "NO",
        "tomtegata-1960s",
        "Tomtegata, Oslo",
        "early 1960s",
        1960,
        1970,
        "Frank Thomassen, Oslo Museum",
        "CC BY-SA 3.0",
        "Tomtegata.jpg",
        1200,
        779,
    ),
    PeriodPhoto(
        "CA",
        "oakwood-1968",
        "Oakwood and St. Clair, Toronto",
        "July 1968",
        1963,
        1974,
        "davidwilson1949",
        "CC BY 2.0",
        "19680707 30 TTC 9142 4442 Oakwood & St. Clair.jpg",
        1200,
        837,
    ),
    PeriodPhoto(
        "DE",
        "tauentzienstrasse-1978",
        "Tauentzienstraße, West Berlin",
        "April 1978",
        1972,
        1984,
        "Lothar Weber",
        "CC BY-SA 4.0",
        "1978-04-XX Berlin-Schöneberg Tauentzienstraße.jpg",
        1200,
        742,
    ),
    PeriodPhoto(
        "NZ",
        "queen-street-1960s",
        "Queen Street, Auckland",
        "1960s",
        1960,
        1972,
        "Gary Robert Wright, Auckland Libraries",
        "CC BY 4.0",
        "Neon lights in Queen Street, Auckland.jpg",
        1200,
        677,
    ),
    PeriodPhoto(
        "AU",
        "flinders-street-1968",
        "Flinders Street Station, Melbourne",
        "1968",
        1963,
        1974,
        "Phillip Capper",
        "CC BY 2.0",
        "Melbourne, 1968 - Flickr - PhillipC.jpg",
        1200,
        753,
    ),
    PeriodPhoto(
        "IT",
        "naples-street-1972",
        "A side street, Naples",
        "March 1972",
        1965,
        1980,
        "Wilford Peloquin",
        "CC BY 2.0",
        "Naples 10 Side street Italy March 1972 (51523403299).jpg",
        1200,
        786,
    ),
    PeriodPhoto(
        "IN",
        "bombay-waterfront-1966",
        "Waterfront near the Gateway of India, Bombay",
        "1966",
        1960,
        1975,
        "Wilford Peloquin",
        "CC BY 2.0",
        "66-263 Bombay nr India Gate India 1966 (51192276007).jpg",
        1200,
        735,
    ),
    PeriodPhoto(
        "TH",
        "bangkok-1971",
        "Bangkok",
        "1971",
        1965,
        1980,
        "Wilford Peloquin",
        "CC BY 2.0",
        "519b Bangkok, Thailand 1971 (51311904047).jpg",
        1200,
        742,
    ),
    PeriodPhoto(
        "CZ",
        "prague-tram-1992",
        "Masaryk Station tram stop, Prague",
        "February 1992",
        1992,
        2001,
        "Felix O",
        "CC BY-SA 2.0",
        "Praha, Tatra KT8D5, rok 1992 (01).jpg",
        1200,
        800,
    ),
    PeriodPhoto(
        "KR",
        "euljiro-1971",
        "Euljiro crossing, Seoul",
        "1971",
        1966,
        1980,
        "Celsus Cooperative (셀수스협동조합)",
        "KOGL Type 1",
        "1971년 을지로 건널목.jpg",
        1200,
        862,
    ),
)


def period_photo(country_code: str, year: int) -> PeriodPhoto | None:
    return next(
        (
            photo
            for photo in PERIOD_PHOTOS
            if photo.country_code == country_code and photo.first_year <= year <= photo.last_year
        ),
        None,
    )


def period_photo_component(country_code: str, year: int) -> dict[str, object] | None:
    """The same shape as a landmark scene, so one cover template shows both."""

    photo = period_photo(country_code, year)
    if photo is None:
        return None
    sources = [(static(photo.static_path(width)), width) for width in PERIOD_PHOTO_WIDTHS]
    return {
        "src": sources[-1][0],
        "srcset": ", ".join(f"{url} {width}w" for url, width in sources),
        "landmark": f"{local_text(photo.place)}, {local_text(photo.dated)}",
        "author_line": _("%(creator)s, %(licence)s, cropped")
        % {"creator": photo.creator, "licence": photo.licence},
        "source_url": photo.source_url,
        "height": photo.height,
    }
