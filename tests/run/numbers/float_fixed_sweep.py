def shown(x: float) -> None:
    print(f"{x:.0f} {x:.1f} {x:.2f} {x:.3f} {x:.6f} {x:.9f} {x:.15f} {x:.19f} {x:.20f} {x:.25f}")
    print(f"{x:.1%} {x:+.2f} {x: .2f} {x:#.0f} {x:,.2f} {x:012.3f} {x:>14.2f} {x:F} {x:f}")
    print(f"{x:.1g} {x:.3g} {x:.6g} {x:g} {x:.12g} {x:.17g} {x:.18g} {x:#.4g} {x:.5} {x:.3e} {x:G}")


def rounded(x: float) -> None:
    print([round(x, n) for n in range(-3, 21)])


def ties() -> None:
    for n in range(-12, 13):
        for d in [2.0, 4.0, 8.0, 16.0, 1024.0]:
            shown(n / d)
            rounded(n / d)


def scaled() -> None:
    state = 12345
    for i in range(1500):
        state = (state * 1103515245 + 12345) % 2147483648
        high = state
        state = (state * 1103515245 + 12345) % 2147483648
        x = float(high) * 4194304.0 + float(state % 4194304)
        for _ in range(i % 110):
            x = x / 2.0
        shown(-x if i % 3 == 0 else x)
        rounded(x)


def edges() -> None:
    for x in [0.0, -0.0, 9.5, 9.995, 9.996, 99.95, 999999.5, 9999995.0, 0.00009999995, 0.0001, 0.00012345, 1e15, 1e16]:
        shown(x)
        shown(-x)
        rounded(x)
    for x in [123456789012345678.0, 999999999999999999.0, 1e18, 1e19, 1e22, 5e-324, 2.2250738585072014e-308]:
        shown(x)
        rounded(x)
    for k in range(1, 30):
        shown(1.0 / k)
        shown(0.05 * k)
        rounded(0.005 * k)
        shown(float(f"1e{k}") - 0.5)
    print(f"{628741117149505.0:.14g} {56988915463705.0:.13g} {56988915463705.0:.13G} {1e100:g} {1e-7:.3G} {0.00001:#g}")
    print(f"{float('inf'):g} {float('-inf'):G} {float('nan'):.2g} {1234567.0:,g} {1e16:.0g} {-0.0:g} {100000.0:.6g}")


def main() -> None:
    ties()
    scaled()
    edges()


if __name__ == "__main__":
    main()
