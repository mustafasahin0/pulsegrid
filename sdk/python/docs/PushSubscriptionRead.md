# PushSubscriptionRead

One of the caller's push subscriptions (key material withheld).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**endpoint_host** | **str** |  | 
**id** | **int** |  | 
**last_used_at** | **datetime** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.push_subscription_read import PushSubscriptionRead

# TODO update the JSON string below
json = "{}"
# create an instance of PushSubscriptionRead from a JSON string
push_subscription_read_instance = PushSubscriptionRead.from_json(json)
# print the JSON string representation of the object
print(PushSubscriptionRead.to_json())

# convert the object into a dict
push_subscription_read_dict = push_subscription_read_instance.to_dict()
# create an instance of PushSubscriptionRead from a dict
push_subscription_read_from_dict = PushSubscriptionRead.from_dict(push_subscription_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


