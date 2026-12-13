# Shortlist Across Turns

Live OpenRouter agent transcript. Tool results are included for verification.

**User:** Find product code FST-HB-M12X50 and show its details.

**Tool call:** `search_products` with `{"query": "FST-HB-M12X50"}`

**Tool result:** `{"status":"selected","product":{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","score":1.8656,"exact":true},"results":[{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","score":1.8656,"exact":true}]}`

**Tool call:** `get_product_details` with `{"product_id": "P-0001"}`

**Tool result:** `{"status":"ok","product":{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","price":1.85,"currency":"MYR","uom":"PCS","stock":420,"description":"Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank."}}`

**Agent:** The product code **FST-HB-M12X50** corresponds to the **Hex Bolt M12 x 50mm**. Here are the details:

- **Category:** Fasteners
- **Price:** 1.85 MYR
- **Stock:** 420 units available
- **Description:** Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank.

**User:** Add 2 of P-0001 to my shortlist.

**Tool call:** `add_to_shortlist` with `{"product_id": "P-0001", "quantity": 2}`

**Tool result:** `{"status":"added","id":"P-0001","quantity_added":2}`

**Agent:** I've added 2 of the **Hex Bolt M12 x 50mm** (P-0001) to your shortlist.

**User:** Add 3 more of P-0001 to my shortlist.

**Tool call:** `add_to_shortlist` with `{"product_id": "P-0001", "quantity": 3}`

**Tool result:** `{"status":"added","id":"P-0001","quantity_added":3}`

**Agent:** I've added 3 more of the **Hex Bolt M12 x 50mm** (P-0001) to your shortlist.

**User:** Show my shortlist and the total.

**Tool call:** `get_shortlist` with `{}`

**Tool result:** `{"status": "ok", "items": [{"id": "P-0001", "name": "Hex Bolt M12 x 50mm", "quantity": 5, "uom": "PCS", "price": 1.85}], "item_count": 1, "more_items": 0, "known_total_myr": 9.25, "unpriced_item_count": 0}`

**Agent:** Your shortlist contains the following item:

- **Hex Bolt M12 x 50mm**
  - **Quantity:** 5 PCS
  - **Price per unit:** 1.85 MYR
  - **Total:** 9.25 MYR

You have 1 item in total.
