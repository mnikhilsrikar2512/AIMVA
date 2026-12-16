from app import hashtags


def test_tags_come_from_the_business_place_and_trade():
    tags = hashtags.build("Sri Dental", "Dental clinic", "Kukatpally, Hyderabad")
    assert tags[:4] == ["#SriDental", "#KukatpallyDentist", "#Kukatpally", "#Dentist"] and len(tags) <= hashtags.MAX


def test_owner_tags_are_cleaned_and_added_once():
    assert hashtags.clean("#a b, #a") == ["#A", "#B"]
    assert hashtags.with_tags("Book today.", ["#SriDental", "#Kukatpally"]) == "Book today.\n\n#SriDental #Kukatpally"
    assert hashtags.with_tags("Book today. #SriDental", ["#SriDental"]) == "Book today. #SriDental"
    assert hashtags.with_tags("Book today.", []) == "Book today."


def test_search_words_for_search_ads():
    words = hashtags.keywords("Sri Dental", "Dental clinic", "Kukatpally, Hyderabad")
    assert words[:2] == ["dentist in kukatpally", "dentist near me"] and "sri dental" in words


def test_nothing_against_ad_rules_gets_in():
    tags = hashtags.build("Slim Fast Clinic", "Weight loss clinic", "Pune")
    assert not any("weight" in t.lower() or "loss" in t.lower() for t in tags)
    assert hashtags.with_tags("Hi.", ["#GuaranteedResults", "#Pune"]) == "Hi.\n\n#Pune"
    assert not hashtags.allowed("loan for bad credit") and hashtags.allowed("dentist in pune")


def test_new_campaigns_come_with_tags(auth_client):
    c = auth_client.post("/api/campaigns", json={"platform": "meta", "name": "Sri Dental · Kukatpally", "daily_budget": 500,
                                                 "targeting": {"locations": "Kukatpally, Hyderabad"}}).json()
    assert "#SriDental" in c["creative"]["hashtags"] and "#Kukatpally" in c["creative"]["hashtags"]
    assert c["creative"]["keywords"]
