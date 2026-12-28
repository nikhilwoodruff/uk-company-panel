-- Use one source document, one date and only unambiguous company facts for each equation.
create temp table bad_assets as
select member,period_end,
min(-value) filter(metric='current_assets') as nc,min(-value) filter(metric='fixed_assets') as nf,
min(-value) filter(metric='separate_prepayments') as nh,min(-value) filter(metric='unpaid_share_capital') as nu
from obs where status='rejected' and reason='negative_asset' and scope='company'
and metric in ('current_assets','fixed_assets','separate_prepayments','unpaid_share_capital')
group by all having count(distinct metric)=count(*);

create temp table suspected as
with sums as (
    select *,coalesce(x,y) accrual,coalesce(x_pos,y_pos) accrual_pos,
        coalesce(c,nc,0)+coalesce(h,nh,0)-coalesce(w,0) net,
        coalesce(f,nf,0)+coalesce(u,j,nu,0) long_assets,
        coalesce(l,0)+coalesce(s,0)+coalesce(p,0) deductions
    from books left join bad_assets using(member,period_end)
    where nc is not null or nf is not null or nh is not null or nu is not null
       or (coalesce(x,y)>0 and s is null) or (a<0 and e=-a) or t<0 or n<0
), evidence as (
    select *,net+long_assets as top,
        (t_pos<accrual_pos and accrual_pos<a_pos and s is null and accrual>0 and
         (x is null or y is null or x=y) and ends_with(member,'.html')) as on_face,
        (n<>0 and -n=net and (nc is not null or nh is not null or
             (t=net+long_assets and t=a+deductions))) as reverse_n,
        if(reverse_n,-n,n)+long_assets as subtotal
    from sums
)
select *,
    -- A numeric residual alone cannot place accruals inside or outside creditors.
    on_face and t-a-deductions=accrual and (e is null or e=a)
        and (subtotal=t or subtotal is null) as move_accrual,
    -- Require two routes to the same magnitude, including an independent positive equity figure
    -- or the balance after deducting longer-term liabilities.
    ((t<0 and -t=subtotal and (net=n or reverse_n)
        and (-t=a+deductions or (-t>=e and e=-a and e>0) or (-t=e+deductions and e=a)))
        or (t<0 and -t=a+deductions and a=e and a>0 and n>0 and abs(net-n)<=1
            and (subtotal=-t or (f is null and nf is null and -t>=subtotal)))) as reverse_t,
    (a<0 and e=-a and e<=subtotal and subtotal=if(reverse_t,-t,t)
        and (net=n or reverse_n) and (e+deductions=subtotal or
          (nc is not null and reverse_t and e+deductions<subtotal))) as reverse_a,
    (abs(n)=abs(net) and (n=net or reverse_n) and subtotal=if(reverse_t,-t,t)
        and (reverse_a or t=a+deductions or reverse_t or move_accrual)) as supports_assets
from evidence;

create temp table candidates as
select company_number,period_end,member,archive,role,field,cast(amount as decimal(18,2)) as amount,
    if(field='separate_accruals','face_accrual','sign') as rule
from (select company_number,period_end,member,archive,role,
    if(move_accrual,accrual,null) as separate_accruals,
    if(reverse_a,-a,null) as net_assets,
    if(reverse_t,-t,null) as total_assets_less_current_liabilities,
    if(reverse_n and supports_assets,-n,null) as net_current_assets,
    if(supports_assets and c is null,nc,null) as current_assets,
    if(supports_assets and f is null,nf,null) as fixed_assets,
    if(supports_assets and h is null,nh,null) as separate_prepayments,
    if(supports_assets and u is null and j is null,nu,null) as unpaid_share_capital
    from suspected)
unpivot(amount for field in (separate_accruals,net_assets,total_assets_less_current_liabilities,
    net_current_assets,current_assets,fixed_assets,separate_prepayments,unpaid_share_capital))
where amount<>0;
