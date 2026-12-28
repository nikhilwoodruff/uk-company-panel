-- A table row can only add to an existing current filing in the same archive.
create temp table hits as
select split_part(member,'_',3) company_number,try_strptime(left(split_part(member,'_',4),8),'%Y%m%d')::date period_end,
       member,regexp_extract(filename,'([^/]+[.]zip)[.]parquet$',1) archive,field,min(amount) amount
from notes group by 1,2,3,4,5 having min(amount)=max(amount);

create temp table scored as
select h.*,case
    when field='separate_prepayments' then current_assets+amount-coalesce(creditors_within_one_year,0)=net_current_assets
    when field='unpaid_share_capital' then total_assets_less_current_liabilities=amount+coalesce(fixed_assets,0)+net_current_assets
        or (net_assets=amount and net_current_assets is null and current_assets is null)
    when field='accruals_deferred_income' then amount<=creditors_within_one_year and amount<>coalesce(separate_accruals,0)
        and (total_assets_less_current_liabilities-net_assets=coalesce(creditors_after_one_year,0)+coalesce(separate_accruals,0)+coalesce(provisions,0))
    when field='deferred_tax' then amount=provisions
    when field='investment_property' then amount+coalesce(property_plant_equipment,0)+coalesce(intangible_assets,0)+coalesce(investments,0)=fixed_assets
    when field='debtors_after_one_year' then amount<=debtors
    else false end as corroborated
from hits h join accounts using(company_number,period_end)
anti join review r using(company_number,period_end,field)
where own_filing_held and exists (from figures f where h.company_number=f.company_number and h.period_end=f.period_end
    and h.member=f.source_document and h.archive=f.source_archive and basis='as_filed');
