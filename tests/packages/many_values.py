import tinypkg

A0 = A1 = A2 = A3 = A4 = A5 = A6 = A7 = A8 = A9 = 0
B0 = B1 = B2 = B3 = B4 = B5 = B6 = B7 = B8 = B9 = 0
C0 = C1 = C2 = C3 = C4 = C5 = C6 = C7 = C8 = C9 = 0
D0 = D1 = D2 = D3 = D4 = D5 = D6 = D7 = D8 = D9 = 0
E0 = E1 = E2 = E3 = E4 = E5 = E6 = E7 = E8 = E9 = 0
F0 = F1 = F2 = F3 = F4 = F5 = F6 = F7 = F8 = F9 = 0
G0 = G1 = G2 = G3 = G4 = G5 = G6 = G7 = G8 = G9 = 0
NOTES: list[str] = []


def note(text: str) -> int:
    global A0, G9, NOTES
    A0 += 1
    G9 += 1
    NOTES.append(text)
    return len(NOTES)


def fill(n: int) -> None:
    global A0, A1, A2, A3, A4, A5, A6, A7, A8, A9
    global B0, B1, B2, B3, B4, B5, B6, B7, B8, B9
    global C0, C1, C2, C3, C4, C5, C6, C7, C8, C9
    global D0, D1, D2, D3, D4, D5, D6, D7, D8, D9
    global E0, E1, E2, E3, E4, E5, E6, E7, E8, E9
    global F0, F1, F2, F3, F4, F5, F6, F7, F8, F9
    global G0, G1, G2, G3, G4, G5, G6, G7, G8, G9
    A0 = A1 = A2 = A3 = A4 = A5 = A6 = A7 = A8 = A9 = n
    B0 = B1 = B2 = B3 = B4 = B5 = B6 = B7 = B8 = B9 = n
    C0 = C1 = C2 = C3 = C4 = C5 = C6 = C7 = C8 = C9 = n
    D0 = D1 = D2 = D3 = D4 = D5 = D6 = D7 = D8 = D9 = n
    E0 = E1 = E2 = E3 = E4 = E5 = E6 = E7 = E8 = E9 = n
    F0 = F1 = F2 = F3 = F4 = F5 = F6 = F7 = F8 = F9 = n
    G0 = G1 = G2 = G3 = G4 = G5 = G6 = G7 = G8 = G9 = n


def main() -> None:
    fill(2)
    n: int = tinypkg.call_back("note", "a")
    m: int = tinypkg.call_back("note", "b")
    print(n, m, NOTES, A0, G8, G9)
