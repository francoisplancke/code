import unittest
from legal.obligations.actor_ontology import classify, CONCEPTS, HEADS
from legal.obligations.catalog_query import _args

class Actors(unittest.TestCase):
    def test_bilingual(self):
        for a in ('Every employer','les employeurs concernés','les employeurs exposant leurs salariés','l’employeur'):
            self.assertEqual(classify(a).actor_code,'EMPLOYEUR')
    def test_no_role_inference(self):
        for a in ('entreprise','chef d’établissement','entreprise utilisatrice','travailleur'):
            self.assertNotEqual(classify(a).actor_code,'EMPLOYEUR')
        for a in ('représentant de l’employeur','employeur ou salarié','employeur et fabricant','exploitant de réseau','ancien employeur'):
            self.assertEqual(classify(a).status,'UNRESOLVED')
    def test_missing(self):
        for a in (None,'','  '): self.assertEqual(classify(a).status,'MISSING')
    def test_role(self):
        self.assertEqual(classify('employeur').legal_role,'UNDETERMINED')
    def test_filters(self):
        for code in CONCEPTS: self.assertEqual(_args({'actor':code})['actor'],code)
    def test_aliases(self):
        self.assertEqual(len(HEADS),sum(len(v[2]) for v in CONCEPTS.values()))
