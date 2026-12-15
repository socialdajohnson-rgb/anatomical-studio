"""Offline synthetic rehearsal. This never approves a case or authorizes any action.

The caller supplies trusted local source and configuration digests for the current
headers and three preview records. This checks consistency, not authenticity,
human authorship, or visual coverage. A bound result still needs manager review.
"""
from coverage_flags import coverage
from pixel_budget import pixel_budget
from rescale_bounds import rescale_bounds
from review_binding import bind_review, ReviewBindingError
from review_eligibility import assess
from series_gate import gate
from series_identity import verify_identity
from slice_order import order_slices


def screen(slot, plan, headers, syntaxes, budget, source, config, views, observations):
    """Return only a fixed status. No identifiers, digests or technical details."""
    if type(slot) is not str or slot not in ('A','B','C'):
        return 'invalid_slot'
    if type(plan) is not dict or type(headers) is not list:
        return 'technical_hold'
    result = assess(plan,headers,syntaxes,budget,identity=verify_identity,
                    geometry=gate,pixels=pixel_budget)
    if not result['ok']:
        return 'technical_hold'
    try:
        indices = order_slices(headers)['order']
    except ValueError:
        return 'technical_hold'
    bounds = rescale_bounds([headers[i] for i in indices])
    if not bounds['ok'] or not bounds['fits_float32']:
        return 'technical_hold'
    try:
        bound = bind_review(source,views,config)
    except ReviewBindingError:
        return 'evidence_hold'
    shape = (len(headers),headers[0]['Rows'],headers[0]['Columns'])
    if tuple(record[3] for record in bound['views']) != shape:
        return 'evidence_hold'
    if observations is None:
        return 'pending'
    if (type(observations) is not dict or set(observations) != {'slot','review_digest','flags'}
            or observations['slot'] != slot
            or observations['review_digest'] != bound['review_digest']):
        return 'evidence_hold'
    return coverage(slot,observations['flags'])['state']
