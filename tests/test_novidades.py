import os
import tempfile
import unittest
from unittest import mock

import novidades
import version


class Novidades(unittest.TestCase):
    def test_quem_atualizou_ve_uma_vez_e_instalacao_nova_nao_ve(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(novidades.paths, "data_dir", lambda: d):
            novo = {}
            self.assertIsNone(novidades.pendente(novo))
            self.assertEqual(novo["news_seen"], novidades.VERSAO)

            open(os.path.join(d, "cache.json"), "w").close()
            self.assertEqual(novidades.pendente({}), novidades.NOVO)
            self.assertIsNone(novidades.pendente({"news_seen": novidades.VERSAO}))

    def test_no_lancamento_o_texto_e_da_versao_lancada(self):
        if not version.BETA:
            self.assertEqual(novidades.VERSAO, version.VERSION)


if __name__ == "__main__":
    unittest.main()
