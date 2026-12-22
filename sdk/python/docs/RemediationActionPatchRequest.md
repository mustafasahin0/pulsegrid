# RemediationActionPatchRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**body_template** | **str** |  | [optional] 
**cooldown_seconds** | **int** |  | [optional] 
**enabled** | **bool** |  | [optional] 
**headers** | **Dict[str, str]** |  | [optional] 
**method** | **str** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**name** | **str** |  | [optional] 
**url** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.remediation_action_patch_request import RemediationActionPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of RemediationActionPatchRequest from a JSON string
remediation_action_patch_request_instance = RemediationActionPatchRequest.from_json(json)
# print the JSON string representation of the object
print(RemediationActionPatchRequest.to_json())

# convert the object into a dict
remediation_action_patch_request_dict = remediation_action_patch_request_instance.to_dict()
# create an instance of RemediationActionPatchRequest from a dict
remediation_action_patch_request_from_dict = RemediationActionPatchRequest.from_dict(remediation_action_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


