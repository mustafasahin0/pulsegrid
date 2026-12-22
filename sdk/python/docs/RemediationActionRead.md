# RemediationActionRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_type** | **str** |  | 
**body_template** | **str** |  | [optional] 
**cooldown_seconds** | **int** |  | 
**created_at** | **datetime** |  | 
**enabled** | **bool** |  | 
**headers** | **Dict[str, str]** |  | [optional] 
**id** | **int** |  | 
**method** | **str** |  | 
**monitor_id** | **int** |  | [optional] 
**monitor_name** | **str** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**trigger** | **str** |  | 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.remediation_action_read import RemediationActionRead

# TODO update the JSON string below
json = "{}"
# create an instance of RemediationActionRead from a JSON string
remediation_action_read_instance = RemediationActionRead.from_json(json)
# print the JSON string representation of the object
print(RemediationActionRead.to_json())

# convert the object into a dict
remediation_action_read_dict = remediation_action_read_instance.to_dict()
# create an instance of RemediationActionRead from a dict
remediation_action_read_from_dict = RemediationActionRead.from_dict(remediation_action_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


