import os
import webbrowser


def main() -> None:
    os.environ["BROWSER"] = "echo page %s:echo"
    print(webbrowser.open("http://localhost/a?b=c"), webbrowser.open_new_tab("http://localhost"))


if __name__ == "__main__":
    main()
