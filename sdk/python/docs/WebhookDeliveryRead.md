# WebhookDeliveryRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**attempt** | **int** |  | [optional] [default to 1]
**delivered_at** | **datetime** |  | 
**duration_ms** | **int** |  | [optional] 
**endpoint_id** | **int** |  | 
**error_message** | **str** |  | [optional] 
**event_type** | **str** |  | 
**group_id** | **str** |  | [optional] 
**id** | **int** |  | 
**next_attempt_at** | **datetime** |  | [optional] 
**payload_json** | **str** |  | 
**response_status** | **int** |  | [optional] 
**status** | **str** |  | [optional] 
**success** | **bool** |  | 

## Example

```python
from pulsegrid_sdk.models.webhook_delivery_read import WebhookDeliveryRead

# TODO update the JSON string below
json = "{}"
# create an instance of WebhookDeliveryRead from a JSON string
webhook_delivery_read_instance = WebhookDeliveryRead.from_json(json)
# print the JSON string representation of the object
print(WebhookDeliveryRead.to_json())

# convert the object into a dict
webhook_delivery_read_dict = webhook_delivery_read_instance.to_dict()
# create an instance of WebhookDeliveryRead from a dict
webhook_delivery_read_from_dict = WebhookDeliveryRead.from_dict(webhook_delivery_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


