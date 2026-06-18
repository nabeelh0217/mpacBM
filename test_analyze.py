"""Quick smoke-tests for the detection logic."""
from analyze_tweets import detect_specific_target

SHOULD_FLAG = [
    ("someone should burn Al-Noor Mosque down",         "named_mosque",    "Al-Noor"),
    ("burn that mosque in Christchurch",                 "location_mention","Christchurch"),
    ("Masjid Al-Rahman should be burned",               "named_mosque",    "Al-Rahman"),
    ("burn the mosque at 45 Finsbury Park Road",        "location_mention", None),  # address
    ("the East London Mosque needs to burn",            "named_mosque",    "East London"),
    ("burn the mosque near Queens",                      "location_mention","Queens"),
]

SHOULD_NOT_FLAG = [
    "someone should burn a mosque",
    "burn every mosque",
    "all mosques should burn",
    "they want to burn the mosque",
]

def test_flagged():
    for text, expected_reason, expected_target in SHOULD_FLAG:
        flagged, reason, target = detect_specific_target(text)
        assert flagged, f"Expected FLAGGED but got clean for: {text!r}"
        assert reason == expected_reason, f"Wrong reason '{reason}' for: {text!r}"
        if expected_target:
            assert expected_target.lower() in target.lower(), \
                f"Target '{target}' didn't contain '{expected_target}' for: {text!r}"
        print(f"  PASS  [{reason}] target={target!r:30s}  tweet={text!r}")

def test_not_flagged():
    for text in SHOULD_NOT_FLAG:
        flagged, reason, target = detect_specific_target(text)
        assert not flagged, f"Expected CLEAN but got flagged ({reason}, {target!r}) for: {text!r}"
        print(f"  PASS  (clean)  tweet={text!r}")

if __name__ == "__main__":
    print("=== Should-flag cases ===")
    test_flagged()
    print("\n=== Should-not-flag cases ===")
    test_not_flagged()
    print("\nAll tests passed.")
