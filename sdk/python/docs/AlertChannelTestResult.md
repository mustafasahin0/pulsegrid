# AlertChannelTestResult

Result of POST /alert-channels/{id}/test — mirrors WebhookTestResult.  A test fires one *real* trigger against PagerDuty/Opsgenie (single attempt, no retry scheduling); ``delivered``/``status_code`` report that attempt, and ``error`` is a generic reason when nothing was attempted (invalid channel configuration).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**delivered** | **bool** |  | 
**error** | **str** |  | [optional] 
**status_code** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.alert_channel_test_result import AlertChannelTestResult

# TODO update the JSON string below
json = "{}"
# create an instance of AlertChannelTestResult from a JSON string
alert_channel_test_result_instance = AlertChannelTestResult.from_json(json)
# print the JSON string representation of the object
print(AlertChannelTestResult.to_json())

# convert the object into a dict
alert_channel_test_result_dict = alert_channel_test_result_instance.to_dict()
# create an instance of AlertChannelTestResult from a dict
alert_channel_test_result_from_dict = AlertChannelTestResult.from_dict(alert_channel_test_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


