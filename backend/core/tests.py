from django.test import SimpleTestCase

from .uploads import extension_for, random_name


class UploadNameTests(SimpleTestCase):
    def test_extension_for_a_format(self):
        self.assertEqual(extension_for("JPEG"), ".jpg")
        self.assertEqual(extension_for("WEBP"), ".webp")
        self.assertEqual(extension_for("BMP"), ".bmp")
        self.assertEqual(extension_for(None), "")
        self.assertEqual(extension_for("NOT A FORMAT"), "")

    def test_random_name_keeps_only_the_extension(self):
        name = random_name("covers", "Jan Kowalski/../x.PNG")
        self.assertRegex(name, r"^covers/[0-9a-f]{32}\.png$")
