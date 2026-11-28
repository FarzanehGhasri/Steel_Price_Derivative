"""Small in-memory API responses for offline tests; no downloaded files."""


def history_sample() -> dict:
    return {
        "draw": None,
        "recordsTotal": 11143,
        "recordsFiltered": 11143,
        "data": [
            ["84.87", "82.6149", "86.47", "83.3419",
             '<span class="low" dir="ltr">1.4994</span>',
             '<span class="low" dir="ltr">1.8%</span>', "2026/11/27", "1405/09/06"],
            ["83.8144", "83.2544", "85.2324", "84.8413",
             '<span class="high" dir="ltr">1.0979</span>',
             '<span class="high" dir="ltr">1.31%</span>', "2026/11/26", "1405/09/05"],
        ],
    }
