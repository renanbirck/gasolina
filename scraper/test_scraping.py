import unittest, sys

sys.path.append('..')

import scraper_core
from os.path import isfile

class TestScrap(unittest.TestCase):
    result = None

    def test_can_get_of_URL(self):
        """ Verificar que conseguimos chegar no site da prefeitura e obter a página onde estão os links para os PDF. """
        # As pesquisas de 2023 estão no endereço antigo, o último da lista.
        self.result = scraper_core.get_content_of_URL(scraper_core.goal_URLs('2023')[-1])
        self.assertEqual(self.result.status_code, 200)

    def test_can_get_PDF_links(self):
        """ Verificar que conseguimos pegar os links do site anteriormente baixado. """
        # get_PDFs_of_year tenta o endereço novo, que não existe para 2023, e cai no antigo.
        self.result = scraper_core.get_PDFs_of_year('2023')
        self.assertTrue(self.result)
        for link in self.result:
            self.assertEqual(link.endswith('.pdf'), True)

    def test_can_download_PDF_files(self):
        """ Verificar que conseguimos baixar os PDFs. """
        self.result = scraper_core.get_PDFs_of_year('2023')
        target_directory = 'data'
        for pdf in self.result:
            arquivo = scraper_core.download_file(pdf, target_directory)

            print(f'>>> {arquivo}')
            self.assertEqual(isfile(arquivo), True)

if __name__ == '__main__':
    unittest.main()
