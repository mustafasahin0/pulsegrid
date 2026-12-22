# RemediationTestResult

Outcome of ``POST /remediation-actions/{id}/test`` (V12.1).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**duration_ms** | **int** |  | 
**error** | **str** |  | [optional] 
**status_code** | **int** |  | [optional] 
**success** | **bool** |  | 

## Example

```python
from pulsegrid_sdk.models.remediation_test_result import RemediationTestResult

# TODO update the JSON string below
json = "{}"
# create an instance of RemediationTestResult from a JSON string
remediation_test_result_instance = RemediationTestResult.from_json(json)
# print the JSON string representation of the object
print(RemediationTestResult.to_json())

# convert the object into a dict
remediation_test_result_dict = remediation_test_result_instance.to_dict()
# create an instance of RemediationTestResult from a dict
remediation_test_result_from_dict = RemediationTestResult.from_dict(remediation_test_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


