# VapidPublicKey

The deployment's VAPID public key, for PushManager.subscribe.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**public_key** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.vapid_public_key import VapidPublicKey

# TODO update the JSON string below
json = "{}"
# create an instance of VapidPublicKey from a JSON string
vapid_public_key_instance = VapidPublicKey.from_json(json)
# print the JSON string representation of the object
print(VapidPublicKey.to_json())

# convert the object into a dict
vapid_public_key_dict = vapid_public_key_instance.to_dict()
# create an instance of VapidPublicKey from a dict
vapid_public_key_from_dict = VapidPublicKey.from_dict(vapid_public_key_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


