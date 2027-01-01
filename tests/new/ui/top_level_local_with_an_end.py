class Loud:
    def __del__(self) -> None:
        print("end")


if True:
    loud = Loud()
