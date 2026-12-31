def main() -> None:
    seed = 3
    for i in range(300):
        seed = (seed * 1103515245 + 12345) % 2147483648
        n = seed // 65536 % 70
        text = ""
        for _ in range(n):
            seed = (seed * 1103515245 + 12345) % 2147483648
            text += "abé"[seed // 65536 % 3]
        seed = (seed * 1103515245 + 12345) % 2147483648
        a = seed // 65536 % (n + 1)
        part = text[a : a + seed // 7 % 20 + 1] if i % 3 else "ab" * (seed % 9 + 1)
        if part:
            print(text.find(part), text.count(part), text.replace(part, "é_"), text.replace(part, "", 2), part in text, text.upper(), text.split(part))
        v = (seed - 900000000) / (2 ** (seed % 45)) 
        print(f"{v:.0f} {v:.1f} {v:.2f} {v:.5f} {v:.15f} {v:012.3f} {seed % 1000 / 8:.2f} {seed % 100 / 4:.1f} {seed % 100 / 2:.0f} {1e22:.2f} {5e-324:.3f}")
    big = "x" * 5000
    big += "y"
    big += "z" * 5000
    other = big
    big += "w"
    print(len(big), len(other), big.count("z"), "aZ".swapcase(), "Aé".lower())


if __name__ == "__main__":
    main()
