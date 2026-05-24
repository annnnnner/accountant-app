from database import get_connection, init_db


def seed_data() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO task_types (name, upstream_price, downstream_price)
            VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                upstream_price = excluded.upstream_price,
                downstream_price = excluded.downstream_price
            """,
            ("白色绳子", 0.10, 0.08),
        )
        conn.execute(
            """
            INSERT INTO workers (name)
            VALUES (?)
            ON CONFLICT(name) DO NOTHING
            """,
            ("11号楼",),
        )


if __name__ == "__main__":
    init_db()
    seed_data()
    print("数据库初始化完成，测试数据已写入。")
