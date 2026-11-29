"""FY and current-window turnover checks. Percentage rules stay in compare_gst."""
from calendar import monthrange
from datetime import date
from decimal import Decimal

from app.contracts.turnover import compare_gst
from app.content import get_content


def _d(value):
    return Decimal(str(value))


def _checks():
    return get_content().rules['checks']


def _due_rules():
    return get_content().rules['gst']['due_dates']


def _next_month(day):
    if day.month == 12:
        return day.year + 1, 1
    return day.year, day.month + 1


def _as_date(value):
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)


def gst_due_date(period_end, *, frequency, state=None, extension=None):
    """Statutory due date, or None when the applicable date is not known."""
    extension = _as_date(extension)
    if extension is not None:
        return extension
    rules = _due_rules()
    period_end = _as_date(period_end)
    if frequency == 'annual':
        month, day = (int(part) for part in rules['gstr4_month_day'].split('-'))
        return date(period_end.year, month, day)
    year, month = _next_month(period_end)
    if frequency == 'monthly':
        return date(year, month, rules['monthly_3b_day'])
    if frequency == 'cmp08':
        return date(year, month, rules['cmp08_day'])
    if frequency == 'qrmp':
        for day, states in rules['qrmp_by_principal_place'].items():
            if state in states:
                return date(year, month, int(day))
        return None
    return None


def is_whole_quarter(start, end):
    start, end = _as_date(start), _as_date(end)
    if start.day != 1 or start.month not in (1, 4, 7, 10):
        return False
    if (end.year - start.year) * 12 + (end.month - start.month) != 2:
        return False
    return end.day == monthrange(end.year, end.month)[1]


def _kind(period):
    return period.get('return', 'GSTR-3B')


def _turnover_kind(scheme):
    if scheme == 'composition':
        return {'CMP-08'}
    return {'GSTR-3B', '3B'}


def _amount(period, key):
    if period.get(key) is not None:
        return _d(period[key])
    if key == 'tax_inclusive' and period.get('taxable') is not None and period.get('tax') is not None:
        return _d(period['taxable']) + _d(period['tax'])
    return None


def select_comparable_periods(periods, *, window_start, window_end, frequency, as_of,
                              scheme='regular', state=None):
    """Periods fully inside the window whose due date has passed.

    QRMP contributes a whole quarter or nothing. A missing due date is pending.
    """
    window_start, window_end, as_of = _as_date(window_start), _as_date(window_end), _as_date(as_of)
    chosen, pending = [], []
    allowed = _turnover_kind(scheme)
    for period in periods:
        if _kind(period) not in allowed:
            continue
        start, end = _as_date(period['start']), _as_date(period['end'])
        if frequency == 'qrmp' and not is_whole_quarter(start, end):
            continue
        if start < window_start or end > window_end:
            continue
        due = gst_due_date(end, frequency=frequency, state=state, extension=period.get('extension'))
        if due is None:
            pending.append(period)
            continue
        if as_of <= due:
            continue
        if _amount(period, 'tax_inclusive') is None:
            pending.append(period)
            continue
        chosen.append(period)
    return chosen, pending


def _normalize(items):
    findings = []
    for item in items:
        if item[0] == 'WARN':
            findings.append({'code': item[1], 'reason': item[2], 'severity': 'WARN'})
        else:
            findings.append({'code': None, 'reason': item[-1], 'severity': item[0]})
    return findings


def pnl_vs_itr(revenue, itr_turnover):
    if revenue is None or itr_turnover is None:
        return []
    tolerance = _d(_checks()['pnl_vs_itr_tolerance_rupees'])
    if abs(_d(revenue) - _d(itr_turnover)) > tolerance:
        return [{'code': 'W_TURNOVER_MISMATCH', 'reason': 'pnl_vs_itr', 'severity': 'WARN'}]
    return []


def financial_year_findings(*, registered, gst_taxable=None, itr_turnover=None, outward_tax=None,
                            gst_tax_inclusive=None, bank_credits=None, pnl_revenue=None,
                            nil_returns=False):
    """Full-year comparisons. Tax-exclusive GST is only compared with ITR."""
    checks = _checks()
    findings = []
    if gst_taxable is not None:
        findings.extend(_normalize(compare_gst(
            checks, registered=registered, nil_returns=nil_returns,
            gst_turnover=gst_taxable, itr=itr_turnover, outward_tax=outward_tax, bank=None,
        )))
    if gst_tax_inclusive is not None:
        findings.extend(_normalize(compare_gst(
            checks, registered=registered, nil_returns=nil_returns,
            gst_turnover=gst_tax_inclusive, bank=bank_credits, itr=None,
        )))
    findings.extend(pnl_vs_itr(pnl_revenue, itr_turnover))
    return findings


def current_window_findings(*, window_start, window_end, periods, frequency, as_of,
                            registered, scheme='regular', state=None, nil_returns=False):
    """Bank credits against GST for due periods enclosed by the D4 window. ITR is not compared."""
    chosen, pending = select_comparable_periods(
        periods, window_start=window_start, window_end=window_end, frequency=frequency,
        as_of=as_of, scheme=scheme, state=state,
    )
    if not chosen:
        return [], pending
    gst = sum((_amount(period, 'tax_inclusive') for period in chosen), Decimal(0))
    banks = [_amount(period, 'bank_credits') for period in chosen]
    bank = None if any(value is None for value in banks) else sum(banks, Decimal(0))
    filed_nil = all(period.get('filed') and _amount(period, 'tax_inclusive') == 0 for period in chosen)
    findings = _normalize(compare_gst(
        _checks(), registered=registered, nil_returns=nil_returns or filed_nil,
        gst_turnover=gst, bank=bank, itr=None,
    ))
    return findings, pending


def gst_returns_missing(periods, *, frequency, as_of, registered, scheme='regular', state=None):
    """Unfiled returns only after the configured due date. Unknown dates stay pending."""
    if not registered:
        return [], []
    warnings, pending = [], []
    as_of = _as_date(as_of)
    for period in periods:
        kind = _kind(period)
        if scheme == 'composition' and kind not in ('CMP-08', 'GSTR-4'):
            continue
        if scheme != 'composition' and kind not in ('GSTR-3B', '3B'):
            continue
        period_frequency = {'GSTR-4': 'annual', 'CMP-08': 'cmp08'}.get(kind, frequency)
        due = gst_due_date(
            period['end'], frequency=period_frequency, state=state, extension=period.get('extension'),
        )
        if due is None:
            pending.append(period)
            continue
        if as_of > due and not period.get('filed'):
            warnings.append({
                'code': 'W_GST_RETURNS_MISSING',
                'reason': kind,
                'severity': 'WARN',
                'period_end': _as_date(period['end']).isoformat(),
            })
    return warnings, pending


def low_bank_use(*, sales=None, digital_receipts=None, net_credits=None):
    """Digital share below rules.flow.low_bank_use_percent, or credits of zero against sales."""
    if net_credits is None and digital_receipts is None:
        return []
    credits = None if net_credits is None else _d(net_credits)
    sales_amount = None if sales is None else _d(sales)
    digital = None if digital_receipts is None else _d(digital_receipts)
    if credits == 0 and sales_amount in (None, Decimal(0)) and digital in (None, Decimal(0)):
        return []
    percent = _d(get_content().rules['flow']['low_bank_use_percent'])
    if credits == 0 and sales_amount is not None and sales_amount > 0:
        return [{'code': 'W_LOW_BANK_USE', 'reason': 'zero_credits', 'severity': 'WARN'}]
    if sales_amount not in (None, Decimal(0)) and digital is not None and digital * 100 < percent * sales_amount:
        return [{'code': 'W_LOW_BANK_USE', 'reason': 'digital_share', 'severity': 'WARN'}]
    return []
