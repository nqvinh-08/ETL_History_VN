"""Load: đồng bộ dữ liệu từ dbt marts (nếu có) vào schema app một cách idempotent, giữ đúng source_id và file_page."""
import os
import psycopg

SQL = """
insert into app.periods select id, name, start_year, end_year, sort_order from dbt_seeds.periods on conflict do nothing;
insert into app.places(id, source_name) select id, name from dbt_seeds.places on conflict do nothing;
insert into app.figures select id, name from dbt_seeds.figures on conflict do nothing;
insert into app.events(code) select event_code from dbt_marts.publish_events order by 1 on conflict (code) do nothing;
insert into app.event_versions(event_id, version_no, status, title, start_year, date_text, date_certainty)
 select e.id, 1, 'draft', p.title, p.start_year, p.date_text, p.date_certainty
 from dbt_marts.publish_events p join app.events e on e.code = p.event_code order by e.code
 on conflict (event_id, version_no) do update set title = excluded.title, start_year = excluded.start_year,
   date_text = excluded.date_text, date_certainty = excluded.date_certainty
 where app.event_versions.status = 'draft';
"""

LINKS = [
    ("event_version_places", "place_id", "select event_code, place_id from dbt_marts.publish_event_places"),
    ("event_version_figures", "figure_id", "select event_code, figure_id from dbt_marts.publish_event_figures"),
    (
        "event_version_sources",
        "source_id, printed_page, file_page",
        "select event_code, source_id, printed_page, file_page from dbt_marts.publish_event_sources where source_id is not null",
    ),
]


def main() -> None:
    with psycopg.connect(os.environ["DB_URL"]) as con:
        with con.transaction():
            con.execute(SQL)
            for table, cols, query in LINKS:
                picked = ", ".join("q." + c.strip() for c in cols.split(","))
                con.execute(
                    f"""insert into app.{table}(event_version_id, {cols})
                    select v.id, {picked} from ({query}) q
                    join app.events e on e.code = q.event_code
                    join app.event_versions v on v.event_id = e.id and v.version_no = 1 and v.status = 'draft'
                    on conflict do nothing"""
                )
    print("Đã nạp bổ sung từ dbt marts vào schema app")


if __name__ == "__main__":
    main()
