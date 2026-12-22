# DeliveryHealthReport

Delivery health over a trailing window (V14.4).  Counting rule (precise): for webhook and notification deliveries, attempts are grouped by ``group_id`` (a null group is a singleton group per row). A logical delivery is counted in the window when it has at least one attempt row inside the window, and its outcome is its *latest attempt inside the window* (max attempt number, then id): ``delivered`` → delivered, ``failed``/``dead`` → failed, ``retry_scheduled`` → in-flight (counted in ``attempts`` only). Subscriber-webhook rows have no groups and count directly (``sent`` → delivered, ``failed`` → failed, ``queued``/ ``retry_scheduled`` → in-flight). ``attempts`` therefore counts logical deliveries, not raw attempt rows. Org totals aggregate every logical delivery in the org (including notification groups whose channel was since deleted — those appear in totals but in no per-target row); per-target rows additionally include targets with zero activity in the window (success rate null).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**days** | **int** |  | 
**targets** | [**List[DeliveryHealthTarget]**](DeliveryHealthTarget.md) |  | 
**totals** | [**DeliveryHealthTotals**](DeliveryHealthTotals.md) |  | 
**window_start** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.delivery_health_report import DeliveryHealthReport

# TODO update the JSON string below
json = "{}"
# create an instance of DeliveryHealthReport from a JSON string
delivery_health_report_instance = DeliveryHealthReport.from_json(json)
# print the JSON string representation of the object
print(DeliveryHealthReport.to_json())

# convert the object into a dict
delivery_health_report_dict = delivery_health_report_instance.to_dict()
# create an instance of DeliveryHealthReport from a dict
delivery_health_report_from_dict = DeliveryHealthReport.from_dict(delivery_health_report_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


