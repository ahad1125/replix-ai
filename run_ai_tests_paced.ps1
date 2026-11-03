$tests = @(
    "test_ai_creates_single_item_order",
    "test_ai_creates_multi_item_order",
    "test_ai_rejects_order_for_nonexistent_product",
    "test_ai_rejects_order_exceeding_stock",
    "test_ai_order_reuses_existing_customer_by_phone",
    "test_ai_modify_order_add_item",
    "test_ai_modify_order_change_quantity",
    "test_ai_modify_order_remove_item",
    "test_ai_modify_rejects_when_no_active_order",
    "test_ai_cancel_order_restores_inventory",
    "test_ai_cancel_rejects_when_no_active_order",
    "test_ai_track_order_returns_status",
    "test_ai_track_order_no_orders_at_all"
)

foreach ($t in $tests) {
    Write-Host "=== Running $t ===" -ForegroundColor Cyan
    pytest app/tests/test_ai_ordering.py app/tests/test_ai_order_management.py -k $t -v -s
    Write-Host "Waiting 45s before next test..." -ForegroundColor Yellow
    Start-Sleep -Seconds 60
}