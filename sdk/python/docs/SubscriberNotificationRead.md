# SubscriberNotificationRead

Broadcast log row with the joined subscriber/incident context.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**attempts** | **int** |  | [optional] [default to 0]
**channel** | **str** |  | 
**created_at** | **datetime** |  | 
**delivered_at** | **datetime** |  | [optional] 
**event_type** | **str** |  | [optional] [default to 'incident.opened']
**id** | **int** |  | 
**incident_id** | **int** |  | 
**incident_title** | **str** |  | 
**last_error** | **str** |  | [optional] 
**next_attempt_at** | **datetime** |  | [optional] 
**status** | **str** |  | 
**subscriber_endpoint** | **str** |  | 
**subscriber_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.subscriber_notification_read import SubscriberNotificationRead

# TODO update the JSON string below
json = "{}"
# create an instance of SubscriberNotificationRead from a JSON string
subscriber_notification_read_instance = SubscriberNotificationRead.from_json(json)
# print the JSON string representation of the object
print(SubscriberNotificationRead.to_json())

# convert the object into a dict
subscriber_notification_read_dict = subscriber_notification_read_instance.to_dict()
# create an instance of SubscriberNotificationRead from a dict
subscriber_notification_read_from_dict = SubscriberNotificationRead.from_dict(subscriber_notification_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


