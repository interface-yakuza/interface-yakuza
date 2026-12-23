"""Garantias para as cores de uso compartilhado."""
import unittest
from PIL import Image
import acentos_menus as acentos
import tema_yakuza as tema


class Acentos(unittest.TestCase):
    def test_neutros_transparentes_alfa_e_dimensoes(self):
        im = Image.new("RGBA", (5, 1))
        im.putdata([(85, 30, 30, 204), (84, 84, 84, 240), (0, 0, 0, 255),
                    (200, 130, 125, 0), (255, 255, 255, 255)])
        for ganhos in tema.TEMA["acentos_menus"].values():
            nova = acentos.ajustar(im, ganhos)
            self.assertEqual(im.size, nova.size)
            self.assertEqual(im.getchannel("A").tobytes(), nova.getchannel("A").tobytes())
            self.assertEqual(im.tobytes()[4:], nova.tobytes()[4:])
            self.assertLess(nova.getpixel((0, 0))[1], 30)

    def test_efeito_opcional(self):
        acentos.aplicar(None, {}, None, None)


if __name__ == "__main__":
    unittest.main()
