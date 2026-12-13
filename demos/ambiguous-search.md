# Ambiguous Search

Live OpenRouter agent transcript. Tool results are included for verification.

**User:** Find a hex bolt.

**Tool call:** `search_products` with `{"query": "hex bolt"}`

**Tool result:** `{"status":"needs_clarification","question":"Which of these products did you mean? Please pick an ID.","results":[{"id":"P-0009","code":"FST-HB-M16X80","name":"Hex Bolt M16 x 80mm","category":"Fasteners","score":0.7972,"exact":false},{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","score":0.7876,"exact":false},{"id":"P-0003","code":"FST-HB-M10X40","name":"Hex Bolt M10 x 40mm","category":"Fasteners","score":0.7869,"exact":false},{"id":"P-0002","code":"FST-HB-M12X50-HD","name":"Hex Bolt M12 x 50mm HD","category":"Fasteners","score":0.7629,"exact":false},{"id":"P-0007","code":"FST-AB-10X100","name":"Anchor Bolt 10 x 100mm","category":"Fasteners","score":0.4304,"exact":false}]}`

**Agent:** Which of these products did you mean? Please pick an ID.
- P-0009: Hex Bolt M16 x 80mm (FST-HB-M16X80)
- P-0001: Hex Bolt M12 x 50mm (FST-HB-M12X50)
- P-0003: Hex Bolt M10 x 40mm (FST-HB-M10X40)
- P-0002: Hex Bolt M12 x 50mm HD (FST-HB-M12X50-HD)
- P-0007: Anchor Bolt 10 x 100mm (FST-AB-10X100)

**User:** I choose P-0001. Show me its details.

**Tool call:** `get_product_details` with `{"product_id": "P-0001"}`

**Tool result:** `{"status":"ok","product":{"id":"P-0001","code":"FST-HB-M12X50","name":"Hex Bolt M12 x 50mm","category":"Fasteners","price":1.85,"currency":"MYR","uom":"PCS","stock":420,"description":"Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank."}}`

**Agent:** Here are the details for the Hex Bolt M12 x 50mm:

- **ID:** P-0001
- **Code:** FST-HB-M12X50
- **Category:** Fasteners
- **Price:** RM 1.85
- **Unit of Measure:** PCS
- **Stock:** 420 available
- **Description:** Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank.

Would you like to add this item to your shortlist?

**User:** Find a jacket.

**Tool call:** `search_products` with `{"query": "jacket"}`

**Tool result:** `{"status":"alternative","results":[{"id":"P-0052","code":"SFT-VST-HV","name":"High Visibility Vest","category":"Safety Equipment","score":0.8809,"exact":false}],"question":"Would a High Visibility Vest work as an alternative to a jacket? Please choose its ID if you want it."}`

**Agent:** Would a High Visibility Vest work as an alternative to a jacket? Please choose its ID if you want it.
- P-0052: High Visibility Vest (SFT-VST-HV)
