# RemediationRunRow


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
from pulsegrid_sdk.models.remediation_run_row import RemediationRunRow

# TODO update the JSON string below
json = "{}"
# create an instance of RemediationRunRow from a JSON string
remediation_run_row_instance = RemediationRunRow.from_json(json)
# print the JSON string representation of the object
print(RemediationRunRow.to_json())

# convert the object into a dict
remediation_run_row_dict = remediation_run_row_instance.to_dict()
# create an instance of RemediationRunRow from a dict
remediation_run_row_from_dict = RemediationRunRow.from_dict(remediation_run_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


