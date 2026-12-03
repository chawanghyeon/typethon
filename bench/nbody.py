import math
from dataclasses import dataclass

from typethon import inout


@dataclass
class Body:
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    mass: float


def advance(bodies: inout[list[Body]], dt: float) -> None:
    n = len(bodies)
    for i in range(n):
        for j in range(i + 1, n):
            dx = bodies[i].x - bodies[j].x
            dy = bodies[i].y - bodies[j].y
            dz = bodies[i].z - bodies[j].z
            d2 = dx * dx + dy * dy + dz * dz
            mag = dt / (d2 * math.sqrt(d2))
            mi = bodies[i].mass * mag
            mj = bodies[j].mass * mag
            bodies[i].vx -= dx * mj
            bodies[i].vy -= dy * mj
            bodies[i].vz -= dz * mj
            bodies[j].vx += dx * mi
            bodies[j].vy += dy * mi
            bodies[j].vz += dz * mi
    for i in range(n):
        bodies[i].x += dt * bodies[i].vx
        bodies[i].y += dt * bodies[i].vy
        bodies[i].z += dt * bodies[i].vz


def energy(bodies: list[Body]) -> float:
    e = 0.0
    n = len(bodies)
    for i in range(n):
        speed2 = bodies[i].vx * bodies[i].vx + bodies[i].vy * bodies[i].vy + bodies[i].vz * bodies[i].vz
        e += 0.5 * bodies[i].mass * speed2
        for j in range(i + 1, n):
            dx = bodies[i].x - bodies[j].x
            dy = bodies[i].y - bodies[j].y
            dz = bodies[i].z - bodies[j].z
            e -= bodies[i].mass * bodies[j].mass / math.sqrt(dx * dx + dy * dy + dz * dz)
    return e


def offset_momentum(bodies: inout[list[Body]], solar_mass: float) -> None:
    px = 0.0
    py = 0.0
    pz = 0.0
    for b in bodies:
        px += b.vx * b.mass
        py += b.vy * b.mass
        pz += b.vz * b.mass
    bodies[0].vx = -px / solar_mass
    bodies[0].vy = -py / solar_mass
    bodies[0].vz = -pz / solar_mass


def main() -> None:
    pi = 3.141592653589793
    solar_mass = 4.0 * pi * pi
    days = 365.24
    bodies = [
        Body(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, solar_mass),
        Body(
            4.84143144246472090e00,
            -1.16032004402742839e00,
            -1.03622044471123109e-01,
            1.66007664274403694e-03 * days,
            7.69901118419740425e-03 * days,
            -6.90460016972063023e-05 * days,
            9.54791938424326609e-04 * solar_mass,
        ),
        Body(
            8.34336671824457987e00,
            4.12479856412430479e00,
            -4.03523417114321381e-01,
            -2.76742510726862411e-03 * days,
            4.99852801234917238e-03 * days,
            2.30417297573763929e-05 * days,
            2.85885980666130812e-04 * solar_mass,
        ),
        Body(
            1.28943695621391310e01,
            -1.51111514016986312e01,
            -2.23307578892655734e-01,
            2.96460137564761618e-03 * days,
            2.37847173959480950e-03 * days,
            -2.96589568540237556e-05 * days,
            4.36624404335156298e-05 * solar_mass,
        ),
        Body(
            1.53796971148509165e01,
            -2.59193146099879641e01,
            1.79258772950371181e-01,
            2.68067772490389322e-03 * days,
            1.62824170038242295e-03 * days,
            -9.51592254519715870e-05 * days,
            5.15138902046611451e-05 * solar_mass,
        ),
    ]
    offset_momentum(bodies, solar_mass)
    print(energy(bodies))
    steps = 1000
    for _ in range(steps):
        advance(bodies, 0.01)
    print(energy(bodies))


if __name__ == "__main__":
    main()
