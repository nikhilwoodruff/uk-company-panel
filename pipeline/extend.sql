-- Match accepted company contexts to the actual filing and reporting interval.
create temp table reported as
with facts as (
 select split_part(split_part(filename,'/',-1),'.',1) source_sha256,member,field,
        try_cast("start" as date) start_date, try_cast("end" as date) end_date,
        try_cast(amount as decimal(18,2)) as value
 from raw where reason is null
), matched as (
 select company_number,end_date period_end,field,value,archive,member,published,
        end_date=f.period_end as own,start_date
 from facts join filings f using(source_sha256,member) join sources using(source_sha256)
 where f.reason is null and value is not null and start_date<=end_date
   and ((end_date=f.period_end and start_date=f.period_start)
     or (end_date=f.period_start-1 and end_date-start_date between 0 and 550))
)
select company_number,period_end,field,min(value) as value,archive,member,own,published
from matched group by all having min(value)=max(value) and min(start_date)=max(start_date);

-- Within a publication date abstain on competing values. Prefer own reports.
create temp table picks as
with daily as (
 select * from reported window w as (partition by company_number,period_end,field,own,published)
 qualify min(value) over w=max(value) over w
), latest as (
 select * from daily qualify row_number() over (
    partition by company_number,period_end,field,own order by published desc, archive,member)=1
)
select company_number,period_end,field,value,
       if(own,'as_filed','next_filing') as basis,
       coalesce(own and value<>lead(value) over w,false) as restated_next_year,
       archive source_archive,member source_document
from latest window w as (partition by company_number,period_end,field order by own desc)
qualify row_number() over w=1;

create temp table checks as
select p.*, case
  when field='cost_of_sales' then turnover-gross_profit
  when field='tax_on_profit' then profit_before_tax-profit
  end as implied
from picks p join accounts using(company_number,period_end);

create temp table additions as
select company_number,period_end,'shareholder_funds' as field,
       try_cast(value as decimal(18,2)) as value,
       if(basis='own','as_filed','next_filing') as basis,coalesce(restated,false) restated_next_year,
       archive source_archive,split_part(split_part(observation_id,'/',2),'#',1) source_document
from (from historical where metric='equity') h
join sources s on s.source_sha256=split_part(observation_id,'/',1)
join accounts using(company_number,period_end)
anti join (from review where field='net_assets') r using(company_number,period_end)
where try_cast(value as decimal(18,2)) is not null
and (net_assets is null or net_assets=0 or value<>-net_assets)
union all
select * exclude(implied) from checks
where (implied is null or abs(value-implied)<=1)
  and (value>=0 or field='tax_on_profit');
