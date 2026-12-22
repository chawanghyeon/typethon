import subprocess


def captured() -> None:
    r = subprocess.run(["echo", "hi"], capture_output=True, text=True, check=False)
    print(r.returncode, repr(r.stdout), repr(r.stderr))
    b = subprocess.run(["echo", "bytes"], capture_output=True, check=False)
    print(b.returncode, b.stdout, b.stderr)
    script = "echo out; echo err >&2"
    both = subprocess.run(
        ["sh", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False
    )
    print(repr(both.stdout))
    quiet = subprocess.run(["sh", "-c", "echo gone"], stdout=subprocess.DEVNULL, check=False)
    print(quiet.returncode)
    failed = subprocess.run(["sh", "-c", "echo e >&2; exit 3"], capture_output=True, text=True, check=False)
    print(failed.returncode, repr(failed.stderr))
    try:
        failed.check_returncode()
    except subprocess.CalledProcessError as e:
        print(e)


def options() -> None:
    print(subprocess.run(["cat"], input="abc\r\n", capture_output=True, text=True, check=False).stdout.encode("utf-8"))
    print(subprocess.run(["cat"], input=b"xyz", capture_output=True, check=False).stdout)
    print(subprocess.run(["pwd"], cwd="/", capture_output=True, text=True, check=False).stdout, end="")
    env = {"PATH": "/usr/bin:/bin", "GREETING": "hey"}
    print(
        subprocess.run(["sh", "-c", "echo $GREETING"], env=env, capture_output=True, text=True, check=False).stdout,
        end="",
    )
    print(subprocess.run("echo $((1 + 2))", shell=True, capture_output=True, text=True, check=False).stdout, end="")
    big = "x" * 1000000
    print(len(subprocess.run(["cat"], input=big, capture_output=True, text=True, check=False).stdout))
    print(subprocess.run(["cat"], stdin=subprocess.DEVNULL, capture_output=True, check=False).stdout)
    print(subprocess.check_output(["echo", "out"]), subprocess.check_output(["echo", "out"], text=True), end="")
    print(subprocess.getoutput("echo hi"), subprocess.getstatusoutput("echo no; exit 4"))
    print(subprocess.call(["true"]), subprocess.call(["false"]), subprocess.check_call(["true"]))


def failures() -> None:
    try:
        subprocess.run(["false"], check=True)
    except subprocess.CalledProcessError as e:
        print(e, e.returncode, e.cmd)
    try:
        subprocess.check_output(["sh", "-c", "echo o; echo e >&2; exit 2"], stderr=subprocess.PIPE, text=True)
    except subprocess.CalledProcessError as e:
        print(e, repr(e.output), repr(e.stderr))
    try:
        subprocess.run("exit 5", shell=True, check=True)
    except subprocess.CalledProcessError as e:
        print(e)
    try:
        subprocess.run(["sh", "-c", "kill -9 $$"], check=True)
    except subprocess.CalledProcessError as e:
        print(e, e.returncode)
    try:
        subprocess.run(["sleep", "5"], timeout=0.2, check=False)
    except subprocess.TimeoutExpired as e:
        print(e.cmd, 0.1 < e.timeout <= 0.2)


def refusals() -> None:
    try:
        subprocess.run(["no-such-program-typethon"], check=False)
    except FileNotFoundError as e:
        print(e)
    try:
        subprocess.run(["true"], cwd="/no/such/directory", check=False)
    except FileNotFoundError as e:
        print(e)
    try:
        subprocess.run(["true"], input=b"x", stdin=subprocess.PIPE, check=False)
    except ValueError as e:
        print(e)
    try:
        subprocess.run(["true"], capture_output=True, stdout=subprocess.PIPE, check=False)
    except ValueError as e:
        print(e)
    try:
        subprocess.run(["true"], timeout=5.0, check=True)
        print("fine")
    except subprocess.SubprocessError:
        print("unexpected")


def main() -> None:
    print(subprocess.run(["echo", "utf"], capture_output=True, check=False, encoding="utf-8").stdout)
    captured()
    options()
    failures()
    refusals()


if __name__ == "__main__":
    main()
