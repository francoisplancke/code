import unittest
from legal.obligations.catalog import actor_codes, flatten_json_list, search_document, source_parts
from legal.obligations.catalog_query import _args, _where, _highlight

class CatalogTests(unittest.TestCase):
    def test_actor_variants(self):
        for actor in ('l’employeur','les employeurs','Tout employeur'):
            self.assertEqual(actor_codes(actor),['EMPLOYEUR'])
    def test_no_invented_actor(self):
        self.assertEqual(actor_codes('entreprise'),['ENTREPRISE'])
        for actor in ('employeur ou salarié','exploitant de réseau',None):
            self.assertEqual(actor_codes(actor),[])
    def test_normalization_unicode(self):
        self.assertEqual(actor_codes('l’autorité compétente'),['AUTORITE_COMPETENTE'])
    def test_flatten_lists(self):
        self.assertEqual(flatten_json_list(['A',None,5,'B']),'A ; B')
        self.assertEqual(flatten_json_list({'x':1}),'')
    def test_search_doc(self):
        self.assertIn('employeur',search_document('employeur','OBLIGATION','informer','salariés',['télétravail'],[]))
    def test_eu_source(self):
        row=dict(jurisdiction='EU',eu_provision_id='p1',eu_label='Article 1',eu_title='Titre',eu_kind='ARTICLE',eu_date=None)
        self.assertEqual(source_parts(row)[0],'p1')
    def test_fr_source(self):
        row=dict(jurisdiction='FR',fr_source_id='LEGIARTI1',fr_numero='1',fr_title='Titre',fr_kind='CODE',fr_date=None)
        self.assertEqual(source_parts(row)[0],'LEGIARTI1')
    def test_default_excludes_rejected(self):
        where,params=_where(_args({}))
        self.assertIn("s.review_status <> 'REJECTED'",where)
        self.assertEqual(params,[])
    def test_rejected_opt_in(self):
        where,params=_where(_args({'review':'REJECTED'}))
        self.assertNotIn('<>',where)
        self.assertEqual(params,['REJECTED'])
    def test_filters_parameterized(self):
        f=_args({'q':"test' OR 1=1",'actor':'EMPLOYEUR','jurisdiction':'FR'})
        where,params=_where(f)
        self.assertNotIn('OR 1=1',where)
        self.assertIn("test' OR 1=1",params)
        self.assertEqual(params[0],'FR')
    def test_unknown_filter_discarded(self):
        self.assertEqual(_args({'modality':'DROP TABLE'})['modality'],'')
    def test_highlight(self):
        self.assertEqual(_highlight('abc xyz','xyz',4,7),('abc ','xyz',''))
        self.assertEqual(_highlight('abc xyz','xyz',0,3),('abc xyz','',''))

if __name__=='__main__': unittest.main()
