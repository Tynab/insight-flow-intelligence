"""Generate the small, fictional TV shows dataset in ./tvshows.

The files follow the same columns as the real TMDB TV shows CSV export the
app loads, so the stack can run, be demoed and be tested without the real
dataset. Every show, company and creator name here is made up.

    python sample-data/generate.py
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent / "tvshows"
rng = random.Random(20261220)

GENRES = ["Drama", "Comedy", "Crime", "Documentary", "Animation", "Sci-Fi & Fantasy", "Reality", "Mystery"]
COUNTRIES = [
    "United States of America",
    "United Kingdom",
    "South Korea",
    "Japan",
    "Vietnam",
    "France",
    "Canada",
]
COMPANIES = [f"Sample Studio {letter}" for letter in "ABCDEFGH"]
CREATORS = [f"Sample Creator {number}" for number in range(1, 11)]
WORDS = [
    "Silent",
    "River",
    "Neon",
    "Harbor",
    "Echo",
    "Paper",
    "North",
    "Glass",
    "Summer",
    "Midnight",
    "Copper",
    "Lantern",
]
NOUNS = ["Files", "Kitchen", "Station", "Diaries", "Signal", "Island", "Academy", "Run", "Hearts", "Code"]


def write(name: str, header: list[str], rows: list[list]) -> None:
    with (OUT / f"{name}.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    shows, votes, air_dates, genres, created_by, companies, countries = [], [], [], [], [], [], []
    used_names: set[str] = set()
    for show_id in range(1, 61):
        while True:
            name = f"{rng.choice(WORDS)} {rng.choice(NOUNS)}"
            if name not in used_names:
                used_names.add(name)
                break
        seasons = rng.randint(1, 8)
        episodes = seasons * rng.randint(6, 13)
        first_air = date(2000, 1, 1) + timedelta(days=rng.randint(0, 9300))
        shows.append(
            [
                show_id,
                name,
                seasons,
                episodes,
                "false",
                str(rng.random() < 0.35).lower(),
                name,
                round(rng.uniform(1, 250), 3),
                rng.choice([22, 25, 30, 45, 50, 60, ""]),
                rng.randint(1, 3),
                rng.randint(1, 4),
            ]
        )
        votes.append([rng.randint(0, 5000), round(rng.uniform(4.5, 9.3), 1), show_id])
        air_dates.append(["true", show_id, first_air.isoformat()])
        air_dates.append(["false", show_id, (first_air + timedelta(days=rng.randint(30, 2500))).isoformat()])
        for genre_id in rng.sample(range(1, len(GENRES) + 1), rng.randint(1, 3)):
            genres.append([show_id, genre_id])
        created_by.append([show_id, rng.randint(1, len(CREATORS))])
        companies.append([show_id, rng.randint(1, len(COMPANIES))])
        countries.append(
            [show_id, rng.choices(range(1, len(COUNTRIES) + 1), weights=[6, 3, 3, 2, 1, 1, 1])[0]]
        )

    write(
        "shows",
        [
            "show_id",
            "name",
            "number_of_seasons",
            "number_of_episodes",
            "adult",
            "in_production",
            "original_name",
            "popularity",
            "eposide_run_time",
            "type_id",
            "status_id",
        ],
        shows,
    )
    write("show_votes", ["vote_count", "vote_average", "show_id"], votes)
    write("air_dates", ["is_first", "show_id", "date"], air_dates)
    write("genre_types", ["genre_type_id", "genre_name"], [[i, g] for i, g in enumerate(GENRES, 1)])
    write("genres", ["show_id", "genre_type_id"], genres)
    write(
        "created_by_types",
        ["created_by_type_id", "created_by_name"],
        [[i, c] for i, c in enumerate(CREATORS, 1)],
    )
    write("created_by", ["show_id", "created_by_type_id"], created_by)
    write(
        "production_company_types",
        ["production_company_type_id", "production_company_name"],
        [[i, c] for i, c in enumerate(COMPANIES, 1)],
    )
    write("production_companies", ["show_id", "production_company_type_id"], companies)
    write(
        "production_country_types",
        ["production_country_type_id", "production_country_name"],
        [[i, c] for i, c in enumerate(COUNTRIES, 1)],
    )
    write("production_countries", ["show_id", "production_country_type_id"], countries)


if __name__ == "__main__":
    main()
