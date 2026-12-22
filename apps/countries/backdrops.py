"""Code-reviewed landmark photographs for the two halves of the converter.

A backdrop is presentation only. It never supports a price, payment or cultural claim, and a
country without an entry keeps the plain country-atmosphere treatment. The files live in
``static/images/country-backdrops`` so that a fresh deployment shows them without a media import.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

BACKDROP_WIDTHS = (640, 1200)


@dataclass(frozen=True, slots=True)
class CountryBackdrop:
    country_code: str
    landmark: str
    slug: str
    creator: str
    licence: str
    source_url: str
    # Set only when the landmark stands in that city, so a city page never borrows another place.
    city_slug: str = ""

    def static_path(self, width: int) -> str:
        code = self.country_code.lower()
        return f"images/country-backdrops/{code}-{self.slug}-{width}.webp"

    @property
    def author_line(self) -> str:
        return f"{self.creator}, {self.licence}, cropped"

    @property
    def credit(self) -> str:
        return f"{self.landmark}: {self.author_line}"


def _commons(file_name: str) -> str:
    return "https://commons.wikimedia.org/wiki/File:" + quote(file_name.replace(" ", "_"))


_BACKDROPS: tuple[CountryBackdrop, ...] = (
    CountryBackdrop(
        country_code="FI",
        landmark="Helsinki Cathedral",
        slug="helsinki-cathedral",
        city_slug="helsinki",
        creator="Diego Delso",
        licence="CC BY-SA 3.0",
        source_url=_commons("Catedral Luterana de Helsinki, Finlandia, 2012-08-14, DD 14.JPG"),
    ),
    CountryBackdrop(
        country_code="JP",
        landmark="Mount Fuji and the Chūreitō pagoda",
        slug="mount-fuji-chureito",
        creator="Ximonic (Simo Räsänen)",
        licence="CC BY-SA 4.0",
        source_url=_commons(
            "Chūrei-tō Pagoda and Mount Fuji in Arakurayama Sengen Park in Fujiyoshida, Yamanashi, Japan, 2024 May.jpg"
        ),
    ),
    CountryBackdrop(
        country_code="US",
        landmark="Statue of Liberty, New York",
        slug="statue-of-liberty",
        city_slug="new-york",
        creator="銀河市長",
        licence="CC BY-SA 4.0",
        source_url=_commons("Statue of liberty front.jpg"),
    ),
    CountryBackdrop(
        country_code="SE",
        landmark="Riddarholmen, Stockholm",
        slug="riddarholmen",
        city_slug="stockholm",
        creator="Hasse A",
        licence="CC BY-SA 3.0",
        source_url=_commons("Stockholm, Gamla stan och Riddarholmen.jpg"),
    ),
    CountryBackdrop(
        country_code="DK",
        landmark="Nyhavn, Copenhagen",
        slug="nyhavn",
        city_slug="copenhagen",
        creator="Jakub Hałun",
        licence="CC BY-SA 4.0",
        source_url=_commons("Nyhavn, Copenhagen, 20220618 1725 7350.jpg"),
    ),
    CountryBackdrop(
        country_code="NO",
        landmark="Geirangerfjord",
        slug="geirangerfjord",
        creator="Ximonic (Simo Räsänen)",
        licence="CC BY-SA 3.0",
        source_url=_commons("Geirangerfjord from Ørnesvingen, 2013 June.jpg"),
    ),
    CountryBackdrop(
        country_code="DE",
        landmark="Brandenburg Gate, Berlin",
        slug="brandenburg-gate",
        city_slug="berlin",
        creator="Fred Romero",
        licence="CC BY 2.0",
        source_url=_commons("Berlin - Brandenburger Tor.jpg"),
    ),
    CountryBackdrop(
        country_code="FR",
        landmark="Eiffel Tower, Paris",
        slug="eiffel-tower",
        city_slug="paris",
        creator="NonOmnisMoriar",
        licence="CC BY-SA 3.0",
        source_url=_commons("Eiffel tower from trocadero.jpg"),
    ),
    CountryBackdrop(
        country_code="SG",
        landmark="Marina Bay Sands",
        slug="marina-bay-sands",
        city_slug="singapore",
        creator="Basile Morin",
        licence="CC BY-SA 4.0",
        source_url=_commons(
            "Marina Bays Sands Hotel and skyline of the Central Business District Singapore.jpg"
        ),
    ),
    CountryBackdrop(
        country_code="CA",
        landmark="Moraine Lake, Banff National Park",
        slug="moraine-lake",
        creator="Tobias Alt",
        licence="CC BY-SA 4.0",
        source_url=_commons("Moraine Lake-Banff NP.JPG"),
    ),
    CountryBackdrop(
        country_code="NZ",
        landmark="Mitre Peak, Milford Sound",
        slug="mitre-peak",
        creator="Bernard Spragg",
        licence="CC0",
        source_url=_commons("Mitre Peak of Milford Sound, New Zealand; February 2015.jpg"),
    ),
    CountryBackdrop(
        country_code="GB",
        landmark="Palace of Westminster and Big Ben, London",
        slug="westminster",
        city_slug="london",
        creator="Christian David",
        licence="CC BY-SA 4.0",
        source_url=_commons(
            "Palace of Westminster seen from the north bank of the Thames, London.jpg"
        ),
    ),
    CountryBackdrop(
        country_code="CH",
        landmark="The Matterhorn",
        slug="matterhorn",
        creator="Dirk Beyer",
        licence="CC BY-SA 3.0",
        source_url=_commons("Matterhorn Riffelsee 2005-06-11.jpg"),
    ),
    CountryBackdrop(
        country_code="AU",
        landmark="Sydney Opera House and Harbour Bridge",
        slug="sydney-opera-house",
        city_slug="sydney",
        creator="DXR",
        licence="CC BY-SA 4.0",
        source_url=_commons("Sydney Opera House and Harbour Bridge, southeast view 20230224 1.jpg"),
    ),
    CountryBackdrop(
        country_code="PL",
        landmark="Wawel Castle, Kraków",
        slug="wawel-castle",
        city_slug="krakow",
        creator="Jakub Hałun",
        licence="CC BY-SA 4.0",
        source_url=_commons("20200826 Wawel i Wisła w Krakowie 1752 1334.jpg"),
    ),
)

COUNTRY_BACKDROPS: dict[str, CountryBackdrop] = {item.country_code: item for item in _BACKDROPS}


def country_backdrop(country_code: str) -> CountryBackdrop | None:
    return COUNTRY_BACKDROPS.get(country_code.upper().strip())
