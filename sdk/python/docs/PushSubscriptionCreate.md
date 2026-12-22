# PushSubscriptionCreate

Browser Web Push subscription keys, as returned by PushManager.  ``endpoint`` must be an https:// URL (validated against SSRF rules); ``p256dh`` must decode to a 65-byte uncompressed P-256 point and ``auth`` to at least 16 bytes. ``auth`` is encrypted at rest and never returned by any read.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auth** | **str** |  | 
**endpoint** | **str** |  | 
**p256dh** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.push_subscription_create import PushSubscriptionCreate

# TODO update the JSON string below
json = "{}"
# create an instance of PushSubscriptionCreate from a JSON string
push_subscription_create_instance = PushSubscriptionCreate.from_json(json)
# print the JSON string representation of the object
print(PushSubscriptionCreate.to_json())

# convert the object into a dict
push_subscription_create_dict = push_subscription_create_instance.to_dict()
# create an instance of PushSubscriptionCreate from a dict
push_subscription_create_from_dict = PushSubscriptionCreate.from_dict(push_subscription_create_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


