"""Analytics tips are for a shopkeeper, in rupees (layman walkthrough 2026-11-29: "Maintain $0 spend… statistically
significant lead data… mid-funnel conversion tactics")."""
from app.routers import analytics as A


def test_dollars_become_rupees():
    assert A.plain_money("Maintain $0 spend until $ 500 is fair") == "Maintain ₹0 spend until ₹500 is fair"
    assert A.plain_money("Try 300 dollars a week") == "Try ₹300 a week"


def test_the_writer_is_asked_for_plain_words_in_rupees(auth_client, monkeypatch):
    seen = []

    def write(prompt, *a, **k):
        seen.append(prompt)
        return "- Spend $200 more on Meta\n- Call back every lead the same day\n- Mark buyers as won"
    monkeypatch.setattr(A, "writer", lambda *a, **k: write)
    out = auth_client.get("/api/analytics/insights").json()
    assert out["items"][0] == "Spend ₹200 more on Meta"
    assert "never $" in seen[0] and "statistically significant" in seen[0]
