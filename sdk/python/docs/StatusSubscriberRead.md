# StatusSubscriberRead

Subscriber as shown in the dashboard — never carries the token.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**channel** | **str** |  | 
**created_at** | **datetime** |  | 
**endpoint** | **str** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**org_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.status_subscriber_read import StatusSubscriberRead

# TODO update the JSON string below
json = "{}"
# create an instance of StatusSubscriberRead from a JSON string
status_subscriber_read_instance = StatusSubscriberRead.from_json(json)
# print the JSON string representation of the object
print(StatusSubscriberRead.to_json())

# convert the object into a dict
status_subscriber_read_dict = status_subscriber_read_instance.to_dict()
# create an instance of StatusSubscriberRead from a dict
status_subscriber_read_from_dict = StatusSubscriberRead.from_dict(status_subscriber_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


