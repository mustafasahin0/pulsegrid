# StatusSubscriberSubscribeRequest

Channel-aware subscribe payload for the public status page (V6.3).  ``endpoint`` is an email address for ``channel='email'`` (normalized to lowercase) or an http(s) URL for ``channel='webhook'``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**channel** | **str** |  | [optional] [default to 'email']
**endpoint** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.status_subscriber_subscribe_request import StatusSubscriberSubscribeRequest

# TODO update the JSON string below
json = "{}"
# create an instance of StatusSubscriberSubscribeRequest from a JSON string
status_subscriber_subscribe_request_instance = StatusSubscriberSubscribeRequest.from_json(json)
# print the JSON string representation of the object
print(StatusSubscriberSubscribeRequest.to_json())

# convert the object into a dict
status_subscriber_subscribe_request_dict = status_subscriber_subscribe_request_instance.to_dict()
# create an instance of StatusSubscriberSubscribeRequest from a dict
status_subscriber_subscribe_request_from_dict = StatusSubscriberSubscribeRequest.from_dict(status_subscriber_subscribe_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


