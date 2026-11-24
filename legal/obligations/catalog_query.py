"""Pure query parsing and safe SQL predicate assembly."""
def _args(args):
    def allowed(name, choices):
        v = (args.get(name) or '').strip()
        return v if v in choices else ''
    try: page = max(1, min(int(args.get('page','1')), 10000))
    except ValueError: page = 1
    return dict(q=(args.get('q') or '').strip()[:200],
                actor=allowed('actor', {'EMPLOYEUR','SALARIE','FABRICANT','IMPORTATEUR','DISTRIBUTEUR',
                    'EXPLOITANT','PRESTATAIRE','AUTORITE_COMPETENTE','COLLECTIVITE','CONSOMMATEUR'}),
                modality=allowed('modality',{'OBLIGATION','PROHIBITION','PERMISSION','EXEMPTION'}),
                jurisdiction=allowed('jurisdiction',{'EU','FR'}),
                review=allowed('review',{'UNREVIEWED','ACCEPTED','NEEDS_REVIEW','REJECTED'}),
                source=(args.get('source') or '').strip()[:100],page=page)


def _where(filters):
    clauses = ["s.review_status <> 'REJECTED'"] if filters['review'] != 'REJECTED' else []
    params=[]
    for field,column in [('jurisdiction','s.jurisdiction'),('modality','s.modality'),('review','s.review_status'),('source','s.source_id')]:
        if filters[field]:
            clauses.append(f'{column} = %s');params.append(filters[field])
    if filters['actor']:
        clauses.append('EXISTS (SELECT 1 FROM legal_obligation_actor a WHERE a.obligation_id=s.obligation_id AND a.actor_code=%s)')
        params.append(filters['actor'])
    if filters['q']:
        clauses.append("s.search_vector @@ websearch_to_tsquery('french',%s)")
        params.append(filters['q'])
    return ' AND '.join(clauses) if clauses else 'TRUE',params



def _highlight(text: str, excerpt: str, start, end):
    if isinstance(start,int) and isinstance(end,int) and 0 <= start < end <= len(text) and text[start:end]==excerpt:
        return text[:start],text[start:end],text[end:]
    return text,'',''
