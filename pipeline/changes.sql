-- A proven current-year subtotal can supersede an opposite-signed later comparative.
-- Where the earlier page scan also reconciled, use its placement to corroborate missing tags.
insert into candidates
select p.company_number,p.period_end,p.source_document,p.source_archive,'current',p.field,p.value,
    if(p.reason='possible_reclassification','face_accrual','balance')
from proposals p anti join candidates c using(company_number,period_end,field)
where p.field='separate_accruals' and p.reason in ('possible_reclassification','balance_check')
  and p.value>0;

delete from candidates c where c.rule='face_accrual' and exists (
   from proposals p where c.company_number=p.company_number and c.period_end=p.period_end
   and c.field=p.field and p.value<>c.amount);

create temp table anchored as
select c.* from candidates c semi join (
    select company_number,period_end,source_document as member,source_archive as archive
    from figures where field in ('net_assets','total_assets_less_current_liabilities','net_current_assets',
                                 'creditors_within_one_year','current_assets','fixed_assets','employees')
) using(company_number,period_end,member,archive);

create temp table moves as
select c.*,f.basis as previous_basis,f.restated_next_year as previous_restated
from anchored c join figures f using(company_number,period_end)
join accounts a using(company_number,period_end)
where c.rule='face_accrual' and f.field='accruals_deferred_income' and f.value=c.amount
and f.source_document=c.member and f.source_archive=c.archive and a.separate_accruals is null;

create temp table edits as
with valid as (
    select c.*,f.value old_value,f.basis old_basis,f.restated_next_year old_restatement
    from anchored c left join figures f using(company_number,period_end,field)
    left join review r using(company_number,period_end,field)
    where c.rule<>'face_accrual' and (r.field is null or
        (r.reason='opposite_equity' and r.source_document=c.member and r.value=-c.amount))
    and (f.value is null or (c.rule='sign' and f.value=-c.amount and (
          (f.source_document=c.member and f.source_archive=c.archive)
          or (f.basis='next_filing' and c.role='current' and c.field='total_assets_less_current_liabilities'))))
    and not (c.field='accruals_deferred_income' and exists (
        from moves m where c.company_number=m.company_number and c.period_end=m.period_end))
), unique_values as (
    select * from valid window w as (partition by company_number,period_end,field) qualify
      min(amount) over w=max(amount) over w and
      row_number() over (partition by company_number,period_end,field order by role desc,rule desc,archive,member)=1
)
select company_number,period_end,field,amount as new_value,old_value,old_basis,old_restatement,
       rule,archive as source_archive,member as source_document,role
from unique_values
union all
select company_number,period_end,field,amount,null,null,null,rule,archive,member,role from moves
union all
select company_number,period_end,'accruals_deferred_income',null,amount,previous_basis,previous_restated,rule,archive,member,role from moves;

create temp table changes as
select e.*, f.source_archive old_archive, f.source_document old_document
from edits e left join figures f using(company_number,period_end,field);
