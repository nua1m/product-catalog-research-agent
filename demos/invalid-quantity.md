# Invalid Quantity

Live OpenRouter agent transcript. Tool results are included for verification.

**User:** Find product code FST-HB-M12X50 and show its details.

**Tool call:** `search_products` with `{"query": "FST-HB-M12X50"}`

**Tool result:** `{"status":"selected","product":{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","score":1.8656,"exact":true},"results":[{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","score":1.8656,"exact":true}]}`

**Tool call:** `get_product_details` with `{"product_id": "P-0001"}`

**Tool result:** `{"status":"ok","product":{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","price":1.85,"currency":"MYR","uom":"PCS","stock":420,"description":"Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank."}}`

**Agent:** Here are the details for the product code **FST-HB-M12X50**:

- **Name:** Hex Bolt M12 x 50mm
- **Category:** Fasteners
- **Price:** 1.85 MYR
- **Stock:** 420 units
- **Description:** Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank.

**User:** Add 0 of P-0001 to my shortlist.

**Agent:** You cannot add a quantity of 0 to your shortlist. Please specify a positive whole number for the quantity.
