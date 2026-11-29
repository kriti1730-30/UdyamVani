"""Arithmetic gates for financial drafts; callers supply the extracted line items."""
from decimal import Decimal

from app.checks.tax import presumptive_44ad, year_block
from app.content import get_content


def _sum(lines):
    return sum((Decimal(str(value)) for value in lines), Decimal(0))


def _tolerance():
    return Decimal(str(get_content().rules['checks']['pnl_vs_itr_tolerance_rupees']))


def validate_drafts(*, assets, liabilities, capital, revenue, expenses, profit,
                    itr_turnover, presumptive_floor):
    """Return failed gate identifiers. Never silently mark a failed draft verified."""
    tolerance = _tolerance()
    capital, profit = Decimal(str(capital)), Decimal(str(profit))
    failures = []
    if capital < 0:
        failures.append('negative_capital')
    if abs(_sum(assets) - (_sum(liabilities) + capital)) > tolerance:
        failures.append('balance_sheet')
    if abs(_sum(revenue) - _sum(expenses) - profit) > tolerance:
        failures.append('profit_and_loss')
    if abs(_sum(revenue) - Decimal(str(itr_turnover))) > tolerance:
        failures.append('itr_turnover')
    if profit < Decimal(str(presumptive_floor)):
        failures.append('presumptive_floor')
    return failures


def validate_line_totals(schedules):
    """Each declared total must equal the sum of its own lines."""
    tolerance = _tolerance()
    failures = []
    for name, schedule in schedules.items():
        if abs(_sum(schedule['lines']) - Decimal(str(schedule['total']))) > tolerance:
            failures.append(name)
    return failures


def validate_capital_rollforward(*, opening, profit, drawings, closing):
    """Prior-year capital rolls forward only when every figure was supplied."""
    if opening is None:
        return []
    if profit is None or drawings is None or closing is None:
        return ['capital_rollforward_incomplete']
    expected = Decimal(str(opening)) + Decimal(str(profit)) - Decimal(str(drawings))
    if abs(expected - Decimal(str(closing))) > _tolerance():
        return ['capital_rollforward']
    return []


def _money(value):
    return Decimal(str(value))


def _lines(value):
    if isinstance(value, (list, tuple)):
        return [_money(item) for item in value]
    return [_money(value)]


def draft_statements(year, *, bank_window, bank_closing, cash_in_hand, stock, debtors, creditors,
                     loans, revenue, expenses, drawings=None, receipts=None):
    """D11 and D14 as on FY-end. Capital is the plug. The D4 window is refused."""
    block = year_block(year)
    if 'fy_end_date' not in block:
        raise ValueError(f'No financial-year end date for {year}')
    if bank_window != 'financial_year':
        raise ValueError('D11 is drafted from the full financial-year statement, not the D4 window')
    supplied = {
        'bank_closing': bank_closing, 'cash_in_hand': cash_in_hand, 'stock': stock,
        'debtors': debtors, 'creditors': creditors, 'loans': loans,
        'revenue': revenue, 'expenses': expenses,
    }
    missing = [name for name, value in supplied.items() if value is None]
    if missing:
        raise ValueError('missing ' + ', '.join(missing))
    assets = {
        'cash_in_hand': _money(cash_in_hand), 'bank': _money(bank_closing),
        'stock': _money(stock), 'debtors': _money(debtors),
    }
    liabilities = {'creditors': _money(creditors), 'loans': _money(loans)}
    capital = sum(assets.values(), Decimal(0)) - sum(liabilities.values(), Decimal(0))
    revenue_lines, expense_lines = _lines(revenue), _lines(expenses)
    profit = sum(revenue_lines, Decimal(0)) - sum(expense_lines, Decimal(0))
    floor = presumptive_44ad(year, receipts) if receipts is not None else None
    gates = validate_drafts(
        assets=list(assets.values()), liabilities=list(liabilities.values()), capital=capital,
        revenue=revenue_lines, expenses=expense_lines, profit=profit,
        itr_turnover=sum(revenue_lines, Decimal(0)),
        presumptive_floor=floor if floor is not None else profit,
    )
    if floor is None:
        gates = [gate for gate in gates if gate != 'presumptive_floor']
    return {
        'as_on': block['fy_end_date'],
        'marked': 'draft',
        'bank_window': 'financial_year',
        'balance_sheet': {'assets': assets, 'liabilities': liabilities, 'capital': capital},
        'profit_and_loss': {'revenue': revenue_lines, 'expenses': expense_lines, 'profit': profit},
        'financial_particulars': {
            'cash_in_hand': assets['cash_in_hand'], 'stock': assets['stock'],
            'debtors': assets['debtors'], 'creditors': liabilities['creditors'],
            'loans': liabilities['loans'], 'capital': capital,
        },
        'drawings': None if drawings is None else _money(drawings),
        'presumptive_floor': floor,
        'gates': gates,
        'verified': gates == [],
        'citation': f'itr.by_tax_year.{year}.fy_end_date',
    }


def project_statements(draft, *, loan_type, tenure_years=None):
    """Roll the draft forward. Working capital uses the configured year count.

    Rules give the period, not a growth rate. Operating lines stay as drafted
    and retained profit is added to cash and capital so the sheet still balances.
    """
    loan = get_content().rules['loan']
    if loan_type == 'working_capital':
        years = int(loan['projected_years_working_capital'])
        citation = 'loan.projected_years_working_capital'
    elif loan_type == 'term':
        if tenure_years is None:
            return {'status': 'incomplete', 'missing': ['loan_tenure'], 'years': None, 'sheets': []}
        years = int(tenure_years)
        if years < 1:
            raise ValueError('Loan tenure is not a positive number of years')
        citation = 'loan.term_projection_period'
    else:
        return {'status': 'incomplete', 'missing': ['projection_period'], 'years': None, 'sheets': []}
    drawings = draft['drawings'] if draft['drawings'] is not None else Decimal(0)
    retained = draft['profit_and_loss']['profit'] - drawings
    assets = dict(draft['balance_sheet']['assets'])
    liabilities = dict(draft['balance_sheet']['liabilities'])
    capital = draft['balance_sheet']['capital']
    sheets = []
    for _ in range(years):
        assets['cash_in_hand'] = assets['cash_in_hand'] + retained
        capital = capital + retained
        sheets.append({'assets': dict(assets), 'liabilities': dict(liabilities), 'capital': capital})
    return {
        'status': 'projected',
        'years': years,
        'basis': 'retained_profit_added_to_cash_and_capital',
        'drawings_assumed_zero': draft['drawings'] is None,
        'sheets': sheets,
        'projected_pnl': draft['profit_and_loss'],
        'citation': citation,
    }


def first_time_readiness(*, filed_before, loan_amount, fy_itr, balance_sheet, pnl,
                         projected_balance_sheet, projected_pnl, current_sales,
                         second_year_present):
    """The document-line package. A missing second year is inform-only."""
    rules = get_content().rules['loan']
    if filed_before or _money(loan_amount) < _money(rules['document_line_amount']):
        return {
            'applies': False, 'ready': None, 'missing': [], 'inform': [],
            'blocks_on_two_years': False,
        }
    present = {
        'financial_year_itr': fy_itr,
        'financial_year_pnl': pnl,
        'financial_year_balance_sheet': balance_sheet,
        'projected_pnl': projected_pnl,
        'projected_balance_sheet': projected_balance_sheet,
        'current_year_sales_to_date': current_sales,
    }
    package = rules['first_time_filer_package_at_or_above_document_line']
    missing = [item for item in package if not present.get(item)]
    return {
        'applies': True,
        'ready': not missing,
        'missing': missing,
        'inform': [] if second_year_present else ['missing_second_year'],
        'blocks_on_two_years': False,
        'citation': 'loan.first_time_filer_package_at_or_above_document_line',
    }
