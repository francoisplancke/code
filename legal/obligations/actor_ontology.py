"""Conservative bilingual actor classification; no network or legal inference."""
import re
import unicodedata
from dataclasses import dataclass, asdict

VERSION = 'r7.6.2-actors-v1'
# code: (French label, broad category, exact lexical heads)
CONCEPTS = {
 'EMPLOYEUR': ('Employeur','PRIVATE_ROLE',('employeur','employeurs','employer','employers')),
 'SALARIE': ('Salarié','PRIVATE_ROLE',('salarié','salariés','employee','employees')),
 'TRAVAILLEUR': ('Travailleur','PRIVATE_ROLE',('travailleur','travailleurs','worker','workers')),
 'FABRICANT': ('Fabricant','PRIVATE_ROLE',('fabricant','fabricants','manufacturer','manufacturers')),
 'IMPORTATEUR': ('Importateur','PRIVATE_ROLE',('importateur','importateurs','importer','importers')),
 'DISTRIBUTEUR': ('Distributeur','PRIVATE_ROLE',('distributeur','distributeurs','distributor','distributors')),
 'EXPLOITANT': ('Exploitant','PRIVATE_ROLE',('exploitant','exploitants','operator','operators')),
 'PRESTATAIRE': ('Prestataire','PRIVATE_ROLE',('prestataire','prestataires','service provider','service providers')),
 'CONSOMMATEUR': ('Consommateur','PRIVATE_ROLE',('consommateur','consommateurs','consumer','consumers')),
 'ENTREPRISE': ('Entreprise','ORGANISATION',('entreprise','entreprises','undertaking','undertakings')),
 'ENTREPRISE_UTILISATRICE': ('Entreprise utilisatrice','ORGANISATION',('entreprise utilisatrice','entreprises utilisatrices')),
 'CHEF_ETABLISSEMENT': ("Chef d’établissement",'PRIVATE_ROLE',("chef d’établissement","chefs d’établissement")),
 'AUTORITE_COMPETENTE': ('Autorité compétente','PUBLIC_ROLE',('autorité compétente','autorités compétentes','competent authority','competent authorities')),
 'COLLECTIVITE': ('Collectivité territoriale','PUBLIC_ROLE',('collectivité territoriale','collectivités territoriales')),
 'ETAT_MEMBRE': ('État membre','PUBLIC_ROLE',('état membre','états membres','member state','member states')),
 'PREFET': ('Préfet','PUBLIC_ROLE',('préfet','préfets')),
 'MINISTRE': ('Ministre','PUBLIC_ROLE',('ministre','ministres','minister','ministers')),
}

def normalize(value):
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in unicodedata.normalize('NFKD',(value or '').casefold()) if not unicodedata.combining(c))))

HEADS = {normalize(a): code for code, (_,_,aliases) in CONCEPTS.items() for a in aliases}
ARTICLES = re.compile(r'^(?:l|le|la|les|un|une|des|tout|toute|tous les|toutes les|chaque|the|a|an|every|each|any|all) ')
# Closed qualifier list: arbitrary trailing text is never accepted.
QUALIFIERS = ('concerne','concernes','concernée','concernées','concerned','exposant leurs salaries','exposant ses salaries')
QUALIFIERS = tuple(normalize(q) for q in QUALIFIERS)

@dataclass(frozen=True)
class Mapping:
    status: str
    actor_code: str | None = None
    qualifier: str | None = None
    method: str = 'RULE'
    legal_role: str = 'UNDETERMINED'
    reason: str = ''

    def evidence(self): return asdict(self)


def classify(value):
    text = normalize(value)
    if not text: return Mapping('MISSING',reason='empty actor')
    head = ARTICLES.sub('',text,count=1)
    if head in HEADS: return Mapping('MAPPED',HEADS[head],reason='exact lexical head')
    for q in QUALIFIERS:
        if head.endswith(' '+q) and head[:-len(q)-1] in HEADS:
            return Mapping('MAPPED',HEADS[head[:-len(q)-1]],q,reason='closed qualifier rule')
    return Mapping('UNRESOLVED',reason='context or compound actor requires review')


def record_mapping(conn,row):
    import json
    result=classify(row['actor'])
    conn.execute('''INSERT INTO legal_actor_normalization
        (obligation_id,mapping_version,source_checksum,actor_original,status,actor_code,legal_role,evidence)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
        ON CONFLICT DO NOTHING''', (row['obligation_id'],VERSION,row['source_checksum'],row['actor'],result.status,result.actor_code,result.legal_role,json.dumps(result.evidence())))
    return result

# Runtime ontology: a snapshot is fingerprinted, so edits create new observations.
import hashlib
import json

class Ontology:
    def __init__(self, rows):
        self.rows = sorted((tuple(r) for r in rows),key=lambda r: json.dumps(r,ensure_ascii=False))
        self.version = 'r7.6.2.1-' + hashlib.sha256(json.dumps(self.rows,ensure_ascii=False).encode()).hexdigest()
        self.aliases = {}
        for head,j,code,q in self.rows:
            self.aliases.setdefault((head,j),[]).append((code,q))

    @classmethod
    def load(cls,conn):
        return cls(conn.execute('SELECT alias_key,jurisdiction,actor_code,qualifier FROM legal_actor_alias').fetchall())

    def classify(self,value,jurisdiction):
        head=ARTICLES.sub('',normalize(value),count=1)
        if not head: return Mapping('MISSING',reason='MISSING_ACTOR')
        def lookup(h):
            return self.aliases.get((h,jurisdiction),self.aliases.get((h,'*'),[]))
        matches=lookup(head)
        suffix=None
        if not matches:
            for q in QUALIFIERS:
                if head.endswith(' '+q) and lookup(head[:-len(q)-1]):
                    matches=lookup(head[:-len(q)-1]); suffix=q; break
        if len(matches)==1:
            code,q=matches[0]
            return Mapping('MAPPED',code,q or suffix,reason='QUALIFIED_ACTOR' if q or suffix else 'KNOWN_ALIAS')
        if matches: return Mapping('UNRESOLVED',reason='AMBIGUOUS_ACTOR')
        return Mapping('UNRESOLVED',reason=diagnostic(value,head))

def diagnostic(value,head):
    if head in {'il','ils','elle','elles','cette personne','ces personnes'}: return 'ANAPHORA'
    if re.search(r'\b(article|alinea|ladite annexe|mentionne au|mentionnee au)\b',head): return 'LEGAL_REFERENCE'
    if re.match(r'^(demande|facture|declaration|echantillonnage|mesures|systemes|arrete|dispositions)\b',head): return 'NON_ACTOR_SUBJECT'
    if re.search(r'\b(et|ou|and|or)\b',head): return 'COMPOSITE_ACTOR'
    if head in {'personne','personne concernee','groupement','commission'}: return 'GENERIC_ACTOR'
    if re.fullmatch(r"(?:[Ll]['’])?[A-Z]{2,8}",value.strip()): return 'ACRONYM'
    return 'UNKNOWN_CONCEPT'

def record_dynamic(conn,row,ontology):
    result=ontology.classify(row['actor'],row['jurisdiction'])
    conn.execute('''INSERT INTO legal_actor_normalization
        (obligation_id,mapping_version,source_checksum,actor_original,status,actor_code,legal_role,evidence,diagnostic_code)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) ON CONFLICT DO NOTHING''',
        (row['obligation_id'],ontology.version,row['source_checksum'],row['actor'],result.status,result.actor_code,result.legal_role,json.dumps(result.evidence()),result.reason))
    return result
