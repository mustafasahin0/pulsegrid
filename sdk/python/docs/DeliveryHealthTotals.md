# DeliveryHealthTotals

Org-wide logical-delivery totals for the window (all sources).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**attempts** | **int** |  | 
**delivered** | **int** |  | 
**failed** | **int** |  | 
**last_delivered_at** | **datetime** |  | [optional] 
**last_error** | **str** |  | [optional] 
**success_rate** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.delivery_health_totals import DeliveryHealthTotals

# TODO update the JSON string below
json = "{}"
# create an instance of DeliveryHealthTotals from a JSON string
delivery_health_totals_instance = DeliveryHealthTotals.from_json(json)
# print the JSON string representation of the object
print(DeliveryHealthTotals.to_json())

# convert the object into a dict
delivery_health_totals_dict = delivery_health_totals_instance.to_dict()
# create an instance of DeliveryHealthTotals from a dict
delivery_health_totals_from_dict = DeliveryHealthTotals.from_dict(delivery_health_totals_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


