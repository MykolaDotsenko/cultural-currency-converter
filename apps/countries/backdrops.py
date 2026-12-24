"""Code-reviewed landmark photographs for the two halves of the converter.

A backdrop is presentation only. It never supports a price, payment or cultural claim, and a
country without an entry keeps the plain country-atmosphere treatment. The files live in
``static/images/country-backdrops`` so that a fresh deployment shows them without a media import.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.translation import gettext as _

from apps.countries.photo_credits import commons_file_url as _commons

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
        return _("%(creator)s, %(licence)s, cropped") % {
            "creator": self.creator,
            "licence": self.licence,
        }

    @property
    def credit(self) -> str:
        return f"{self.landmark}: {self.author_line}"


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
    # Added with the thirty-country release.
    CountryBackdrop(
        country_code="IT",
        landmark="Colosseum, Rome",
        slug="colosseum",
        city_slug="rome",
        creator="Diliff",
        licence="CC BY-SA 2.5",
        source_url=_commons("Colosseum in Rome, Italy - April 2007.jpg"),
    ),
    CountryBackdrop(
        country_code="ES",
        landmark="Alhambra, Granada",
        slug="alhambra",
        creator="Jebulon",
        licence="Public domain",
        source_url=_commons("Alhambra in the evening.jpg"),
    ),
    CountryBackdrop(
        country_code="PT",
        landmark="Pena Palace, Sintra",
        slug="pena-palace",
        creator="CEphoto, Uwe Aranas",
        licence="CC BY-SA 3.0",
        source_url=_commons("Sintra Portugal Palácio da Pena-01.jpg"),
    ),
    CountryBackdrop(
        country_code="NL",
        landmark="Keizersgracht, Amsterdam",
        slug="amsterdam-canals",
        city_slug="amsterdam",
        creator="Massimo Catarinella",
        licence="CC BY-SA 3.0",
        source_url=_commons("KeizersgrachtReguliersgrachtAmsterdam.jpg"),
    ),
    CountryBackdrop(
        country_code="CZ",
        landmark="Charles Bridge, Prague",
        slug="charles-bridge",
        city_slug="prague",
        creator="DXR",
        licence="CC BY-SA 4.0",
        source_url=_commons(
            "North view of Charles Bridge from Mánesův most, Prague 20160808 1.jpg"
        ),
    ),
    CountryBackdrop(
        country_code="TR",
        landmark="Sultan Ahmed Mosque, Istanbul",
        slug="sultan-ahmed-mosque",
        city_slug="istanbul",
        creator="Moonik",
        licence="CC BY-SA 3.0",
        source_url=_commons("Exterior of Sultan Ahmed I Mosque in Istanbul, Turkey 002.jpg"),
    ),
    CountryBackdrop(
        country_code="KR",
        landmark="Bulguksa temple, Gyeongju",
        slug="bulguksa",
        creator="Basile Morin",
        licence="CC BY-SA 4.0",
        source_url=_commons(
            "Bulguksa temple entrance gate stairs flower bed and blue sky in Gyeongju South Korea.jpg"
        ),
    ),
    CountryBackdrop(
        country_code="TH",
        landmark="Wat Arun, Bangkok",
        slug="wat-arun",
        city_slug="bangkok",
        creator="Diego Delso",
        licence="CC BY-SA 3.0",
        source_url=_commons("Templo Wat Arun, Bangkok, Tailandia, 2013-08-22, DD 37.jpg"),
    ),
    CountryBackdrop(
        country_code="AE",
        landmark="Burj Al Arab, Dubai",
        slug="burj-al-arab",
        city_slug="dubai",
        creator="Diego Delso",
        licence="CC BY-SA 3.0",
        source_url=_commons("Madinat Jumeirah-Dubai3303.JPG"),
    ),
    CountryBackdrop(
        country_code="CN",
        landmark="Great Wall at Badaling",
        slug="great-wall",
        creator="CEphoto, Uwe Aranas",
        licence="CC BY-SA 3.0",
        source_url=_commons("Badaling China Great-Wall-of-China-01.jpg"),
    ),
    CountryBackdrop(
        country_code="IN",
        landmark="Taj Mahal, Agra",
        slug="taj-mahal",
        creator="Yann; edited by King of Hearts",
        licence="CC BY-SA 4.0",
        source_url=_commons("Taj Mahal, Agra, India edit2.jpg"),
    ),
    CountryBackdrop(
        country_code="ID",
        landmark="Prambanan temple, Java",
        slug="prambanan",
        creator="Crisco 1492",
        licence="CC BY-SA 3.0",
        source_url=_commons("Entrance to Prambanan, 23 November 2013.jpg"),
    ),
    CountryBackdrop(
        country_code="MX",
        landmark="El Castillo, Chichén Itzá",
        slug="chichen-itza",
        creator="Daniel Schwen",
        licence="CC BY-SA 4.0",
        source_url=_commons("Chichen Itza 3.jpg"),
    ),
    CountryBackdrop(
        country_code="BR",
        landmark="Corcovado and Rio de Janeiro",
        slug="corcovado",
        creator="Wilfredo Rodríguez (Wilfredor)",
        licence="CC0",
        source_url=_commons(
            "Rio de Janeiro skyline and Sugarloaf Mountain at sunset, Brazil 3.jpg"
        ),
    ),
    CountryBackdrop(
        country_code="ZA",
        landmark="Table Mountain, Cape Town",
        slug="table-mountain",
        city_slug="cape-town",
        creator="Ad Meskens",
        licence="CC BY-SA 4.0",
        source_url=_commons("Cape Town Table Mountain 10.jpg"),
    ),
    CountryBackdrop(
        country_code="UA",
        landmark="Kyiv Pechersk Lavra",
        slug="kyiv-pechersk-lavra",
        city_slug="kyiv",
        creator="Ввласенко",
        licence="CC BY 4.0",
        source_url=_commons("Kyiv Pechersk Lavra - View from the Dnieper River.jpg"),
    ),
)

COUNTRY_BACKDROPS: dict[str, CountryBackdrop] = {item.country_code: item for item in _BACKDROPS}


def country_backdrop(country_code: str) -> CountryBackdrop | None:
    return COUNTRY_BACKDROPS.get(country_code.upper().strip())
