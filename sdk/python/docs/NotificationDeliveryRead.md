# NotificationDeliveryRead

One alert-channel notification attempt from the V14.2 ledger.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**attempt** | **int** |  | [optional] [default to 1]
**channel_id** | **int** |  | [optional] 
**channel_type** | **str** |  | 
**created_at** | **datetime** |  | 
**error_message** | **str** |  | [optional] 
**event_type** | **str** |  | 
**group_id** | **str** |  | [optional] 
**id** | **int** |  | 
**incident_id** | **int** |  | [optional] 
**next_attempt_at** | **datetime** |  | [optional] 
**org_id** | **int** |  | 
**payload_json** | **str** |  | 
**response_status** | **int** |  | [optional] 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.notification_delivery_read import NotificationDeliveryRead

# TODO update the JSON string below
json = "{}"
# create an instance of NotificationDeliveryRead from a JSON string
notification_delivery_read_instance = NotificationDeliveryRead.from_json(json)
# print the JSON string representation of the object
print(NotificationDeliveryRead.to_json())

# convert the object into a dict
notification_delivery_read_dict = notification_delivery_read_instance.to_dict()
# create an instance of NotificationDeliveryRead from a dict
notification_delivery_read_from_dict = NotificationDeliveryRead.from_dict(notification_delivery_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


