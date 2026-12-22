# WebhookTestResult


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**delivered** | **bool** |  | 
**error** | **str** |  | [optional] 
**status_code** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.webhook_test_result import WebhookTestResult

# TODO update the JSON string below
json = "{}"
# create an instance of WebhookTestResult from a JSON string
webhook_test_result_instance = WebhookTestResult.from_json(json)
# print the JSON string representation of the object
print(WebhookTestResult.to_json())

# convert the object into a dict
webhook_test_result_dict = webhook_test_result_instance.to_dict()
# create an instance of WebhookTestResult from a dict
webhook_test_result_from_dict = WebhookTestResult.from_dict(webhook_test_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


