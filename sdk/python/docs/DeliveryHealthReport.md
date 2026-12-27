# DeliveryHealthReport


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


