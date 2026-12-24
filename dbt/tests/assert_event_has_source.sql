-- Mọi sự kiện nạp vào web phải có ít nhất một trang nguồn.
select e.event_code from {{ ref('publish_events') }} e
left join {{ ref('publish_event_sources') }} s using (event_code)
where s.event_code is null
