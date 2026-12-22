# RevisionDiffChange

One field that differs between two revisions.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**var_field** | **str** |  | 
**from_value** | **object** |  | 
**to_value** | **object** |  | 

## Example

```python
from pulsegrid_sdk.models.revision_diff_change import RevisionDiffChange

# TODO update the JSON string below
json = "{}"
# create an instance of RevisionDiffChange from a JSON string
revision_diff_change_instance = RevisionDiffChange.from_json(json)
# print the JSON string representation of the object
print(RevisionDiffChange.to_json())

# convert the object into a dict
revision_diff_change_dict = revision_diff_change_instance.to_dict()
# create an instance of RevisionDiffChange from a dict
revision_diff_change_from_dict = RevisionDiffChange.from_dict(revision_diff_change_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


