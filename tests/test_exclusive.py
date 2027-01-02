"""Regression tests for the GoodsRepublic Exclusive ribbon."""
import unittest

from src.tracker import empty_db, merge_db, parse_page, render


def card(pid, exclusive=False, sold_out=False):
    ribbon = ('<div class="thumbnail_exclusive_info ribbon_exclusive_item">Exclusive</div>'
              if exclusive else '')
    sold = '<span class="product_thumbnail_sold_out"></span>' if sold_out else ''
    return f"""
    <li data-product-id="{pid}">
      <a class="product_preview_link" href="/product/product_page_{pid}.html">
        <img class="thumbnail_img" src="/media/item.webp" alt="Test badge">
      </a>
      <div class="thumbnail_info_left">{ribbon}</div>
      <span class="price_with_unit_offscreen">32.86</span>
      <span class="thumbnail_info_product_title" data-title-default="Test badge"></span>
      {sold}
    </li>
    """


def results(*cards):
    html = f"""
      <input id="inventory_none_fine" checked>
      <span class="paginator_items_total_count">{len(cards)}</span>
      <ul id="product_result_container">{''.join(cards)}</ul>
    """
    return {row["id"]: row for row in parse_page(html)["records"]}


class ExclusiveTests(unittest.TestCase):
    def test_exclusive_ribbon_detected_independently_of_stock(self):
        rows = results(card("9505755", exclusive=True), card("2"),
                       card("3", exclusive=True, sold_out=True))
        self.assertIs(rows["9505755"]["exclusive"], True)
        self.assertIs(rows["9505755"]["sold_out"], False)
        self.assertIs(rows["2"]["exclusive"], False)
        self.assertIs(rows["3"]["exclusive"], True)
        self.assertIs(rows["3"]["sold_out"], True)

    def test_merge_updates_observed_label_without_changing_price_history(self):
        first = "2027-01-01T00:00:00+00:00"
        second = "2027-01-02T00:00:00+00:00"
        db = merge_db(empty_db(), results(card("1", exclusive=True)), 1, first)
        previous = db["products"]["1"]
        self.assertIs(previous["exclusive"], True)

        updated = merge_db(db, results(card("1")), 1, second)["products"]["1"]
        self.assertIs(updated["exclusive"], False)
        self.assertEqual(updated["status"], "in_stock")
        self.assertEqual(updated["first_seen"], first)
        self.assertEqual(updated["price_history"], previous["price_history"])

    def test_missing_products_keep_label_and_legacy_products_stay_unknown(self):
        stamp = "2027-01-01T00:00:00+00:00"
        db = merge_db(empty_db(), results(card("1", exclusive=True), card("2")), 1, stamp)
        del db["products"]["2"]["exclusive"]  # A saved pre-feature record.
        update = merge_db(db, results(card("3")), 1, "2027-01-02T00:00:00+00:00")
        self.assertIs(update["products"]["1"]["exclusive"], True)
        self.assertEqual(update["products"]["1"]["status"], "out_of_stock")
        self.assertNotIn("exclusive", update["products"]["2"])

    def test_dashboard_embeds_label(self):
        db = merge_db(empty_db(), results(card("1", exclusive=True)), 1,
                      "2027-01-01T00:00:00+00:00")
        page = render(db)
        self.assertIn('"exclusive": true', page)
        self.assertIn("p.exclusive===true", page)
        self.assertIn("pill exclusive", page)


if __name__ == "__main__":
    unittest.main()
