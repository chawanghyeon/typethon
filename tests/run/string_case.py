def main() -> None:
    for s in ["Hello, World", "straße", "ǅungla", "İstanbul", "ΣΑΣ ΟΔΟΣ", "Σ", "aΣ", "AΣ.", "A'Σ", "ﬁx", "", "123"]:
        print(s.upper(), s.lower(), s.upper().lower() == s.lower())
    word = "MiXeD"
    print(word.lower() == "mixed", word.upper() + "!")


if __name__ == "__main__":
    main()
