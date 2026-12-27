# RemediationActionRow


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_type** | **str** |  | 
**body_template** | **str** |  | [optional] 
**cooldown_seconds** | **int** |  | 
**created_at** | **datetime** |  | 
**enabled** | **bool** |  | 
**headers** | **str** |  | [optional] 
**id** | **int** |  | 
**method** | **str** |  | 
**monitor_id** | **int** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**trigger** | **str** |  | 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.remediation_action_row import RemediationActionRow

# TODO update the JSON string below
json = "{}"
# create an instance of RemediationActionRow from a JSON string
remediation_action_row_instance = RemediationActionRow.from_json(json)
# print the JSON string representation of the object
print(RemediationActionRow.to_json())

# convert the object into a dict
remediation_action_row_dict = remediation_action_row_instance.to_dict()
# create an instance of RemediationActionRow from a dict
remediation_action_row_from_dict = RemediationActionRow.from_dict(remediation_action_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


