"""Check receipt decision coverage; historical containers are not cast classes."""


def check_receipts(expected, receipts):
    expected = set(expected)
    read, decided = set(), set()
    for receipt in receipts:
        reads = receipt['readCatalogIndices']
        if any(type(i) is not int for i in reads) or len(reads) != len(set(reads)):
            raise ValueError('invalid or duplicate read index')
        read.update(reads)
        for decision in receipt['decisions']:
            indices = decision['indices']
            if not indices or any(type(i) is not int for i in indices):
                raise ValueError('invalid decision indices')
            if not isinstance(decision.get('decision'), str) or not decision['decision'].strip():
                raise ValueError('blank decision reason')
            decided.update(indices)
    if read != expected:
        raise ValueError('read coverage differs: missing='+str(sorted(expected-read))+' extra='+str(sorted(read-expected)))
    if decided != expected:
        raise ValueError('decision coverage differs: missing='+str(sorted(expected-decided))+' extra='+str(sorted(decided-expected)))
    return {'readIndices': len(read), 'decisionIndices': len(decided),
            'missingRead': [], 'missingDecision': [],
            'semanticCoverageInferred': False}
