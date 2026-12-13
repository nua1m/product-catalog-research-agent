"""Small contract checks against the unmodified supplied CatalogService."""

from __future__ import annotations

import asyncio

from catalog import CatalogService, ProductNotFound


async def main() -> None:
    service = CatalogService()
    assert len(service.all_products()) == 63
    assert len(service.list_categories()) == 10
    assert service.get_product("P-0001")["name"] == "Hex Bolt M12 x 50mm"
    try:
        service.get_product("missing")
    except ProductNotFound:
        pass
    else:
        raise AssertionError("Missing product did not raise ProductNotFound")
    assert [row["id"] for row in service.search("cable", limit=3)] == [
        row["id"] for row in await service.search_async("cable", limit=3)
    ]
    first = service.search("cable", limit=2, offset=0)
    second = service.search("cable", limit=2, offset=2)
    assert first and second and first != second
    wrong_category = service.search("cable", category="Fasteners", limit=2)
    assert wrong_category and any(row["category"] != "Fasteners" for row in wrong_category)
    print("Contract checks passed. Finding: search() ignores category filtering.")


if __name__ == "__main__":
    asyncio.run(main())
