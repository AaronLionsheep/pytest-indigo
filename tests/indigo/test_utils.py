from pytest_indigo.indigo.utils import CaptionPlacementEnum, FontTypeEnum


# MARK: ControlPageBaseEnum
class TestControlPageBaseEnum:
    def test_str_names_the_class_and_member(self):
        assert str(CaptionPlacementEnum.CENTER_ON_IMAGE) == (
            "indigo.utils.CaptionPlacementEnum.CENTER_ON_IMAGE"
        )

    def test_str_of_another_subclass(self):
        member = next(iter(FontTypeEnum))

        assert str(member) == f"indigo.utils.FontTypeEnum.{member.name}"
