"""
Disclosure control at the tool boundary (T34; design spec 8.4, rules S1 to S10).

Every Investigator tool result is built with these functions, so the rules
live in one place:
  S2  a group is reported only with at least 10 distinct people
  S4  never leave exactly one group hidden: small groups are merged into one
      "Other" group, taking in the next smallest until the merged group is big
      enough
  S5  no exact 0% or 100% and no small numerators: a whole percentage only
      where the count with the attribute and the count without are both 10+
  S6  counts rounded to the nearest 5; rates from true counts, whole numbers
  S7  text themes need 3 distinct authors; no author over half the items;
      themes shown as a rank and a band, never a precise percentage
  S9  a cut that is mostly hidden is dropped

Sources: Government Analysis Function (2026) statistical disclosure control
guidance (threshold, differencing, rounding; strong for the method); the value
10, the banding and "merge the next smallest" are this project's judgement
calls (design spec Section 17, D28). These rules reduce risk; they do not
prove nobody can be identified.

Standard-library Python only.
"""

from collections import Counter, defaultdict

TOO_SMALL = "too small to report"
SMALL_COUNT = "rate not shown: small count"
OTHER = "Other (small groups merged)"
OTHER_THEMES = "other themes"
ONE_AUTHOR = "not reported: one author accounts for more than half the items"


def round5(n):
    return int(n / 5 + 0.5) * 5


def count_cell(n):
    """S5 and S6 for a count: 0 stays 0, 1 to 9 is never shown, else nearest 5."""
    return 0 if n == 0 else "under 10" if n < 10 else round5(n)


def rate_cell(with_n, without_n, minimum=10, pct=None):
    """S5. Returns a whole percentage, or a band or note as text.
    pct lets the caller pass a rate averaged over weeks; the counts are then
    the smallest weekly counts on each side."""
    total = with_n + without_n
    if pct is None:
        if total == 0:
            return SMALL_COUNT
        pct = 100.0 * with_n / total
    if with_n >= minimum and without_n >= minimum:
        return int(pct + 0.5)
    if pct > 90:
        return "over 90%"
    if pct < 10:
        return "under 10%"
    return SMALL_COUNT


def merge_small(sizes, minimum=10, max_hidden_share=0.6):
    """S2, S4 and S9 for one cut.

    sizes: group -> number of distinct people.
    Returns (plan, outcome). plan maps each reported group to the original
    groups inside it, or is None if the cut is dropped. outcome is written to
    the trace (S8).
    """
    small = sorted(g for g, n in sizes.items() if n < minimum)
    merged = list(small)
    shown = sorted((g for g in sizes if g not in small), key=lambda g: (sizes[g], g))
    while merged and sum(sizes[g] for g in merged) < minimum and shown:
        merged.append(shown.pop(0))            # S4: the next smallest joins the hidden group
    outcome = {"groups_in_cut": len(sizes), "small_groups": len(small),
               "merged_into_other": sorted(merged)}
    if not sizes:
        return None, dict(outcome, dropped="no groups")
    if merged and (sum(sizes[g] for g in merged) < minimum or not shown):
        return None, dict(outcome, dropped="the cut cannot be shown safely; use the function total")
    if len(merged) / len(sizes) > max_hidden_share:
        return None, dict(outcome, dropped="more than 60% of the cut would be merged (S9); "
                                           "use the function total")
    plan = {g: [g] for g in sorted(shown)}
    if merged:
        plan[OTHER] = sorted(merged)
    return plan, dict(outcome, dropped=None)


def share_band(share):
    return ("over 50%" if share > 0.5 else "25% to 50%" if share >= 0.25
            else "10% to 25%" if share >= 0.10 else "under 10%")


def theme_table(items, staff_group_size, minimum=10, theme_min_authors=3):
    """S2 and S7 for text. items: list of (author, code).
    Returns (rows, note). rows: [{"theme", "rank", "band"}], most common first,
    or None with the reason in note."""
    authors = {a for a, _ in items}
    if staff_group_size < minimum or len(authors) < minimum:
        return None, TOO_SMALL
    if max(Counter(a for a, _ in items).values()) * 2 > len(items):
        return None, ONE_AUTHOR
    by_code, n = defaultdict(set), Counter()
    for a, code in items:
        by_code[code].add(a)
        n[code] += 1
    keep = sorted((c for c in by_code if len(by_code[c]) >= theme_min_authors),
                  key=lambda c: (-n[c], c))
    rows = [{"theme": c, "rank": i + 1, "band": share_band(n[c] / len(items))}
            for i, c in enumerate(keep)]
    folded = sum(n[c] for c in by_code if c not in keep)
    if folded:
        rows.append({"theme": OTHER_THEMES, "rank": None, "band": share_band(folded / len(items))})
    return rows, None
