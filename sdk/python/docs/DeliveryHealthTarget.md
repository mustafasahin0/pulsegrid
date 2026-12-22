# DeliveryHealthTarget

Per-target delivery health for one window.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**attempts** | **int** |  | 
**delivered** | **int** |  | 
**failed** | **int** |  | 
**last_delivered_at** | **datetime** |  | [optional] 
**last_error** | **str** |  | [optional] 
**source** | **str** |  | 
**success_rate** | **float** |  | 
**target_id** | **int** |  | [optional] 
**target_label** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.delivery_health_target import DeliveryHealthTarget

# TODO update the JSON string below
json = "{}"
# create an instance of DeliveryHealthTarget from a JSON string
delivery_health_target_instance = DeliveryHealthTarget.from_json(json)
# print the JSON string representation of the object
print(DeliveryHealthTarget.to_json())

# convert the object into a dict
delivery_health_target_dict = delivery_health_target_instance.to_dict()
# create an instance of DeliveryHealthTarget from a dict
delivery_health_target_from_dict = DeliveryHealthTarget.from_dict(delivery_health_target_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


