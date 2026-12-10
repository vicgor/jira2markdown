import pytest

from jira2markdown import convert


class TestImage:
    @pytest.mark.parametrize(
        "src,expected",
        [
            (
                "!http://www.example.com/image.png!",
                "![http://www.example.com/image.png](http://www.example.com/image.png)",
            ),
            ("!attached-image.gif!", "![attached-image.gif](attached-image.gif)"),
        ],
    )
    def test_basic_conversion(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_thumbnail(self) -> None:
        assert convert("!image.jpg|thumbnail!") == "![image.jpg](image.jpg)"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("Hello!image.png!", "Hello!image.png!"),
            ("Я!image.png!", "Я!image.png!"),
            ("}!image.png!", "}![image.png](image.png)"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            (
                "!Снимок экрана 2026-12-02 122607.png|thumbnail!",
                "![Снимок экрана 2026-12-02 122607.png](<Снимок экрана 2026-12-02 122607.png>)",
            ),
            ("!a b.png!", "![a b.png](<a b.png>)"),
            ("!схема.png|width=300!", "![схема.png](схема.png){width=300}"),
        ],
    )
    def test_file_name(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src",
        [
            "Ура! и ещё!",
            "Готово ! Проверьте !",
            "zaimix !126 — https://x/126; моно !202 — https://x/202",
            "!ab!",
        ],
    )
    def test_not_an_image(self, src: str) -> None:
        assert convert(src) == src

    def test_url_line_break(self) -> None:
        assert convert("!http://example.\ncom/image.png!") == "!http://example.\ncom/image.png!"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("!image.jpg|width=300!", "![image.jpg](image.jpg){width=300}"),
            ("!image.jpg| WIDTH  =  300 , HEIGHT=200!", "![image.jpg](image.jpg){width=300 height=200}"),
            ("!image.jpg|align=right, vspace=4!", "![image.jpg](image.jpg)"),
        ],
    )
    def test_image_attributes(self, src: str, expected: str) -> None:
        assert convert(src) == expected
