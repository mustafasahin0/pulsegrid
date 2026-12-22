# RemediationRunRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_id** | **int** |  | 
**created_at** | **datetime** |  | 
**duration_ms** | **int** |  | [optional] 
**error** | **str** |  | [optional] 
**id** | **int** |  | 
**incident_id** | **int** |  | [optional] 
**response_code** | **int** |  | [optional] 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.remediation_run_read import RemediationRunRead

# TODO update the JSON string below
json = "{}"
# create an instance of RemediationRunRead from a JSON string
remediation_run_read_instance = RemediationRunRead.from_json(json)
# print the JSON string representation of the object
print(RemediationRunRead.to_json())

# convert the object into a dict
remediation_run_read_dict = remediation_run_read_instance.to_dict()
# create an instance of RemediationRunRead from a dict
remediation_run_read_from_dict = RemediationRunRead.from_dict(remediation_run_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


